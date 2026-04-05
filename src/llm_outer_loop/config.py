from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import tomllib


@dataclass(slots=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8000


@dataclass(slots=True)
class SchedulerConfig:
    poll_interval_sec: float = 2.0
    max_concurrency: int = 1
    recovery_kill_orphans: bool = True


@dataclass(slots=True)
class AgentConfig:
    command: list[str]
    env: dict[str, str] = field(default_factory=dict)
    cwd: str = "."
    timeout_sec: int = 1800
    done_mode: str = "file_sentinel"
    stdout_marker: str | None = None


@dataclass(slots=True)
class AppConfig:
    project_dir: Path
    task_file: Path
    database: Path
    run_artifact_dir: Path
    server: ServerConfig
    scheduler: SchedulerConfig
    agent: AgentConfig

    @classmethod
    def load(cls, path: str | Path = "orchestrator.toml") -> "AppConfig":
        config_path = Path(path).expanduser().resolve()
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))

        project_dir = Path(data.get("project_dir", config_path.parent)).expanduser()
        if not project_dir.is_absolute():
            project_dir = (config_path.parent / project_dir).resolve()
        else:
            project_dir = project_dir.resolve()

        task_file = _resolve_path(config_path.parent, data.get("task_file", "task.json"))
        database = _resolve_path(config_path.parent, data.get("database", "state.db"))
        run_artifact_dir = _resolve_path(config_path.parent, data.get("run_artifact_dir", ".orchestrator"))

        server_raw = data.get("server", {})
        scheduler_raw = data.get("scheduler", {})
        agent_raw = data.get("agent", {})

        command = agent_raw.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(item, str) for item in command):
            raise ValueError("配置项 [agent].command 必须是非空字符串数组。")

        done_mode = agent_raw.get("done_mode", "file_sentinel")
        if done_mode not in {"file_sentinel", "stdout_marker"}:
            raise ValueError("配置项 [agent].done_mode 只支持 file_sentinel 或 stdout_marker。")
        if done_mode == "stdout_marker" and not agent_raw.get("stdout_marker"):
            raise ValueError("done_mode=stdout_marker 时必须提供 [agent].stdout_marker。")

        return cls(
            project_dir=project_dir,
            task_file=task_file,
            database=database,
            run_artifact_dir=run_artifact_dir,
            server=ServerConfig(
                host=str(server_raw.get("host", "127.0.0.1")),
                port=int(server_raw.get("port", 8000)),
            ),
            scheduler=SchedulerConfig(
                poll_interval_sec=float(scheduler_raw.get("poll_interval_sec", 2.0)),
                max_concurrency=int(scheduler_raw.get("max_concurrency", 1)),
                recovery_kill_orphans=bool(scheduler_raw.get("recovery_kill_orphans", True)),
            ),
            agent=AgentConfig(
                command=command,
                env={str(key): str(value) for key, value in dict(agent_raw.get("env", {})).items()},
                cwd=str(agent_raw.get("cwd", ".")),
                timeout_sec=int(agent_raw.get("timeout_sec", 1800)),
                done_mode=done_mode,
                stdout_marker=agent_raw.get("stdout_marker"),
            ),
        )

    @property
    def agent_cwd(self) -> Path:
        cwd = Path(self.agent.cwd).expanduser()
        if cwd.is_absolute():
            return cwd.resolve()
        return (self.project_dir / cwd).resolve()


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (base_dir / path).resolve()

