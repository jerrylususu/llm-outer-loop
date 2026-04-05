from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any

from .config import AppConfig
from .db import Database, utc_now
from .taskfile import parse_task_file_text


@dataclass(slots=True)
class TailBuffer:
    max_chars: int = 8000
    text: str = ""

    def append(self, chunk: str) -> None:
        self.text = (self.text + chunk)[-self.max_chars :]


@dataclass(slots=True)
class RunningTask:
    task_id: str
    run_id: int
    run_number: int
    process: Any
    stdout_buffer: TailBuffer = field(default_factory=TailBuffer)
    stderr_buffer: TailBuffer = field(default_factory=TailBuffer)
    stdout_marker_seen: bool = False
    cancel_requested: bool = False
    timeout_requested_at: float | None = None
    done_signal: str | None = None
    started_monotonic: float = field(default_factory=time.monotonic)
    prompt_file: Path | None = None
    done_file: Path | None = None
    stream_tasks: list[Any] = field(default_factory=list)


class Orchestrator:
    def __init__(self, config: AppConfig, db: Database):
        self.config = config
        self.db = db
        self._lock = __import__("asyncio").Lock()
        self._loop_task: Any | None = None
        self._running: dict[str, RunningTask] = {}

    async def start(self) -> None:
        self.config.run_artifact_dir.mkdir(parents=True, exist_ok=True)
        self.db.init()
        async with self._lock:
            self._recover_orphans()
            await self.sync_from_disk()
        self._loop_task = __import__("asyncio").create_task(self._scheduler_loop())

    async def stop(self) -> None:
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except __import__("asyncio").CancelledError:
                pass
        for running in self._running.values():
            for task in running.stream_tasks:
                task.cancel()

    async def _scheduler_loop(self) -> None:
        asyncio = __import__("asyncio")
        while True:
            try:
                async with self._lock:
                    try:
                        await self.sync_from_disk()
                    except Exception as exc:  # noqa: BLE001
                        self.db.set_system_state("task_file_last_error", str(exc))
                    await self._poll_running_tasks()
                    await self._launch_ready_task_if_possible()
            except Exception as exc:  # noqa: BLE001
                self.db.set_system_state("scheduler_last_error", str(exc))
            await asyncio.sleep(self.config.scheduler.poll_interval_sec)

    async def sync_from_disk(self) -> None:
        raw_text = self.config.task_file.read_text(encoding="utf-8")
        definitions, source_hash = parse_task_file_text(raw_text)
        self.db.sync_task_definitions(definitions, source_hash=source_hash, synced_at=utc_now())

    async def replace_task_file(self, raw_text: str) -> None:
        definitions, _ = parse_task_file_text(raw_text)
        pretty_json = json.dumps(
            {"tasks": [task.to_record() for task in definitions]},
            ensure_ascii=False,
            indent=2,
        ) + "\n"
        self.config.task_file.write_text(pretty_json, encoding="utf-8")
        async with self._lock:
            await self.sync_from_disk()

    async def manual_sync(self) -> None:
        async with self._lock:
            await self.sync_from_disk()

    async def retry_task(self, task_id: str) -> None:
        async with self._lock:
            self.db.retry_task(task_id, utc_now())

    async def cancel_task(self, task_id: str) -> None:
        async with self._lock:
            running = self._running.get(task_id)
            if running is None:
                raise ValueError("任务当前不在运行。")
            running.cancel_requested = True
            self._terminate_process(running.process.pid)
            await self._poll_running_tasks(force_task_id=task_id)

    def snapshot_task_file(self) -> dict[str, object]:
        return {
            "path": str(self.config.task_file),
            "content": self.config.task_file.read_text(encoding="utf-8"),
            "state": self.db.get_task_file_state(),
        }

    def _recover_orphans(self) -> None:
        rows = self.db.list_running_runs()
        for row in rows:
            pid = row["pid"]
            if pid and _process_exists(pid):
                note = f"启动恢复时发现遗留进程 pid={pid}，已按保守策略标记失败。"
                if self.config.scheduler.recovery_kill_orphans:
                    self._terminate_process(pid)
            else:
                note = "启动恢复时发现 running 记录，但进程已不存在，已标记失败。"
            self.db.recover_orphan_run(row["id"], row["task_id"], note)

    async def _launch_ready_task_if_possible(self) -> None:
        if len(self._running) >= self.config.scheduler.max_concurrency:
            return
        if self.db.count_running_tasks() >= self.config.scheduler.max_concurrency:
            return
        task = self.db.pick_next_ready_task()
        if task is None:
            return

        run_number = self.db.get_next_run_number(task["id"])
        run_dir = self.config.run_artifact_dir / task["id"] / f"run-{run_number:04d}"
        run_dir.mkdir(parents=True, exist_ok=True)
        done_file = run_dir / "done.signal"
        prompt_file = run_dir / "prompt.txt"
        task_snapshot_file = run_dir / "task_snapshot.json"
        task_snapshot = {
            "id": task["id"],
            "description": task["description"],
            "finish_criteria": task["finish_criteria"],
            "priority": task["priority"],
            "depends_on": json.loads(task["depends_on_json"]),
        }
        prompt_snapshot = self._build_prompt(task["id"], run_dir, done_file)
        prompt_file.write_text(prompt_snapshot, encoding="utf-8")
        task_snapshot_file.write_text(json.dumps(task_snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        run_id = self.db.create_run(
            task_id=task["id"],
            run_number=run_number,
            prompt_snapshot=prompt_snapshot,
            task_snapshot_json=json.dumps(task_snapshot, ensure_ascii=False, indent=2),
            started_at=utc_now(),
        )

        env = os.environ.copy()
        env.update(self.config.agent.env)
        env.update(
            {
                "PROJECT_DIR": str(self.config.project_dir),
                "TASK_ID": task["id"],
                "TASK_DESCRIPTION": task["description"],
                "TASK_FINISH_CRITERIA": task["finish_criteria"],
                "TASK_DEPENDS_ON_JSON": task["depends_on_json"],
                "TASK_RUN_ID": str(run_id),
                "TASK_RUN_NUMBER": str(run_number),
                "TASK_RUN_DIR": str(run_dir),
                "TASK_PROMPT_FILE": str(prompt_file),
                "TASK_DONE_FILE": str(done_file),
                "TASK_SNAPSHOT_FILE": str(task_snapshot_file),
            }
        )

        asyncio = __import__("asyncio")
        process = await asyncio.create_subprocess_exec(
            *self.config.agent.command,
            cwd=str(self.config.agent_cwd),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self.db.attach_run_pid(run_id, process.pid)
        running = RunningTask(
            task_id=task["id"],
            run_id=run_id,
            run_number=run_number,
            process=process,
            prompt_file=prompt_file,
            done_file=done_file,
        )
        running.stream_tasks.append(
            asyncio.create_task(
                self._read_stream(process.stdout, running.stdout_buffer, running, is_stdout=True)
            )
        )
        running.stream_tasks.append(
            asyncio.create_task(
                self._read_stream(process.stderr, running.stderr_buffer, running, is_stdout=False)
            )
        )
        self._running[task["id"]] = running

    async def _read_stream(self, stream: Any, buffer: TailBuffer, running: RunningTask, is_stdout: bool) -> None:
        marker = self.config.agent.stdout_marker if is_stdout else None
        while True:
            chunk = await stream.read(1024)
            if not chunk:
                return
            text = chunk.decode("utf-8", errors="replace")
            buffer.append(text)
            if marker and marker in buffer.text:
                running.stdout_marker_seen = True

    async def _poll_running_tasks(self, force_task_id: str | None = None) -> None:
        asyncio = __import__("asyncio")
        task_ids = [force_task_id] if force_task_id else list(self._running.keys())
        now = time.monotonic()
        for task_id in task_ids:
            if task_id is None or task_id not in self._running:
                continue
            running = self._running[task_id]
            if now - running.started_monotonic > self.config.agent.timeout_sec:
                running.cancel_requested = False
                if running.timeout_requested_at is None:
                    running.timeout_requested_at = now
                    self._terminate_process(running.process.pid)
                elif now - running.timeout_requested_at > 5:
                    self._kill_process(running.process.pid)

            return_code = running.process.returncode
            if return_code is None:
                try:
                    return_code = await asyncio.wait_for(running.process.wait(), timeout=0.0)
                except TimeoutError:
                    continue
                except asyncio.TimeoutError:
                    continue

            done_signal = self._resolve_done_signal(running)
            if running.cancel_requested:
                final_status = "cancelled"
                last_error = "任务被手动取消。"
            elif running.timeout_requested_at is not None:
                final_status = "failed"
                last_error = f"任务执行超过 {self.config.agent.timeout_sec} 秒超时。"
            elif done_signal and return_code == 0:
                final_status = "done"
                last_error = None
            else:
                final_status = "failed"
                last_error = "进程退出但未收到完成信号。" if return_code == 0 else f"进程异常退出，exit_code={return_code}"

            finished_at = utc_now()
            self.db.finish_run(
                task_id=task_id,
                run_id=running.run_id,
                final_status=final_status,
                exit_code=return_code,
                done_signal=done_signal,
                stdout_tail=running.stdout_buffer.text,
                stderr_tail=running.stderr_buffer.text,
                finished_at=finished_at,
                last_error=last_error,
            )
            self.db.recompute_states()
            for task in running.stream_tasks:
                task.cancel()
            self._running.pop(task_id, None)

    def _build_prompt(self, task_id: str, run_dir: Path, done_file: Path) -> str:
        task = self.db.get_task(task_id)
        dependencies = self.db.get_task_dependencies(task_id)
        dependency_lines = [
            f"- {row['id']} | {row['status']} | {row['description']}" for row in dependencies
        ] or ["- 无"]
        return "\n".join(
            [
                "你是一个非交互式执行代理，需要在单次运行中推进一个任务。",
                f"项目目录：{self.config.project_dir}",
                f"任务 ID：{task['id']}",
                f"任务描述：{task['description']}",
                f"完成标准：{task['finish_criteria']}",
                "依赖任务摘要：",
                *dependency_lines,
                "执行要求：",
                f"- 工作目录固定为：{self.config.agent_cwd}",
                f"- 运行中间产物目录：{run_dir}",
                f"- 完成时必须写入文件：{done_file}",
                "- 如果无法完成，请以非 0 退出码退出，并在 stderr 给出简要原因。",
            ]
        )

    def _resolve_done_signal(self, running: RunningTask) -> str | None:
        if self.config.agent.done_mode == "file_sentinel":
            if running.done_file and running.done_file.exists():
                running.done_signal = str(running.done_file)
                return running.done_signal
            return None
        if self.config.agent.done_mode == "stdout_marker" and running.stdout_marker_seen:
            running.done_signal = self.config.agent.stdout_marker
            return running.done_signal
        return None

    @staticmethod
    def _terminate_process(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return

    @staticmethod
    def _kill_process(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return


def _process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
