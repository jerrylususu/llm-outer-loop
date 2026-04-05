from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from .taskfile import TaskDefinition

TERMINAL_STATUSES = {"done", "failed", "cancelled"}
MUTABLE_STATUSES = {"pending", "ready"}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    finish_criteria TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    depends_on_json TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    done_from_source INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    run_number INTEGER NOT NULL,
    status TEXT NOT NULL,
    prompt_snapshot TEXT NOT NULL,
    task_snapshot_json TEXT NOT NULL,
    pid INTEGER,
    exit_code INTEGER,
    done_signal TEXT,
    stdout_tail TEXT,
    stderr_tail TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    FOREIGN KEY(task_id) REFERENCES tasks(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_task_runs_task_id_run_number
ON task_runs(task_id, run_number);

CREATE TABLE IF NOT EXISTS system_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path

    def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def set_system_state(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO system_state(key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def get_system_state(self, key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM system_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def get_task_file_state(self) -> dict[str, str | None]:
        return {
            "last_sync_at": self.get_system_state("task_file_last_sync_at"),
            "last_hash": self.get_system_state("task_file_last_hash"),
            "last_error": self.get_system_state("task_file_last_error"),
        }

    def list_tasks(self, active_only: bool = True) -> list[sqlite3.Row]:
        query = "SELECT * FROM tasks"
        params: tuple[object, ...] = ()
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY priority DESC, created_at ASC"
        with self.connect() as conn:
            return conn.execute(query, params).fetchall()

    def get_task(self, task_id: str) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    def get_task_dependencies(self, task_id: str) -> list[sqlite3.Row]:
        task = self.get_task(task_id)
        if not task:
            return []
        dependency_ids = json.loads(task["depends_on_json"])
        if not dependency_ids:
            return []
        placeholders = ", ".join("?" for _ in dependency_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM tasks WHERE id IN ({placeholders}) ORDER BY priority DESC, created_at ASC",
                dependency_ids,
            ).fetchall()
        row_map = {row["id"]: row for row in rows}
        return [row_map[dep_id] for dep_id in dependency_ids if dep_id in row_map]

    def list_runs(self, limit: int = 20, task_id: str | None = None) -> list[sqlite3.Row]:
        query = "SELECT * FROM task_runs"
        params: tuple[object, ...] = ()
        if task_id:
            query += " WHERE task_id = ?"
            params = (task_id,)
        query += " ORDER BY started_at DESC, id DESC LIMIT ?"
        params += (limit,)
        with self.connect() as conn:
            return conn.execute(query, params).fetchall()

    def list_running_runs(self) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(
                """
                SELECT task_runs.*, tasks.description, tasks.finish_criteria
                FROM task_runs
                JOIN tasks ON tasks.id = task_runs.task_id
                WHERE task_runs.status = 'running'
                ORDER BY task_runs.started_at ASC
                """
            ).fetchall()

    def get_next_run_number(self, task_id: str) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(run_number), 0) AS max_run_number FROM task_runs WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        return int(row["max_run_number"]) + 1

    def create_run(
        self,
        task_id: str,
        run_number: int,
        prompt_snapshot: str,
        task_snapshot_json: str,
        started_at: str,
    ) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO task_runs(
                    task_id, run_number, status, prompt_snapshot, task_snapshot_json, started_at
                ) VALUES (?, ?, 'running', ?, ?, ?)
                """,
                (task_id, run_number, prompt_snapshot, task_snapshot_json, started_at),
            )
            conn.execute(
                "UPDATE tasks SET status = 'running', last_error = NULL, updated_at = ? WHERE id = ?",
                (started_at, task_id),
            )
            return int(cursor.lastrowid)

    def attach_run_pid(self, run_id: int, pid: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE task_runs SET pid = ? WHERE id = ?", (pid, run_id))

    def finish_run(
        self,
        task_id: str,
        run_id: int,
        final_status: str,
        exit_code: int | None,
        done_signal: str | None,
        stdout_tail: str,
        stderr_tail: str,
        finished_at: str,
        last_error: str | None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE task_runs
                SET status = ?, exit_code = ?, done_signal = ?, stdout_tail = ?, stderr_tail = ?, finished_at = ?
                WHERE id = ?
                """,
                (final_status, exit_code, done_signal, stdout_tail, stderr_tail, finished_at, run_id),
            )
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (final_status, last_error, finished_at, task_id),
            )

    def retry_task(self, task_id: str, retried_at: str) -> None:
        with self.connect() as conn:
            row = conn.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                raise ValueError(f"任务不存在：{task_id}")
            if row["status"] not in {"failed", "cancelled"}:
                raise ValueError("只有 failed 或 cancelled 状态的任务可以重试。")
            conn.execute(
                """
                UPDATE tasks
                SET status = 'pending', retry_count = retry_count + 1, last_error = NULL, is_active = 1, updated_at = ?
                WHERE id = ?
                """,
                (retried_at, task_id),
            )
        self.recompute_states()

    def archive_missing_tasks(self, incoming_ids: set[str], updated_at: str) -> None:
        with self.connect() as conn:
            existing_rows = conn.execute("SELECT id, status FROM tasks").fetchall()
            for row in existing_rows:
                if row["id"] in incoming_ids:
                    continue
                if row["status"] == "running":
                    continue
                if row["status"] in MUTABLE_STATUSES:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET status = 'cancelled', is_active = 0, updated_at = ?
                        WHERE id = ?
                        """,
                        (updated_at, row["id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE tasks SET is_active = 0, updated_at = ? WHERE id = ?",
                        (updated_at, row["id"]),
                    )

    def sync_task_definitions(self, definitions: list[TaskDefinition], source_hash: str, synced_at: str) -> None:
        incoming_ids = {task.id for task in definitions}
        with self.connect() as conn:
            existing_rows = {
                row["id"]: row for row in conn.execute("SELECT * FROM tasks").fetchall()
            }
            for task in definitions:
                row = existing_rows.get(task.id)
                depends_on_json = json.dumps(task.depends_on, ensure_ascii=False)
                if row is None:
                    status = "done" if task.done else "pending"
                    conn.execute(
                        """
                        INSERT INTO tasks(
                            id, description, finish_criteria, priority, depends_on_json, source_hash, status,
                            retry_count, last_error, done_from_source, is_active, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, 1, ?, ?)
                        """,
                        (
                            task.id,
                            task.description,
                            task.finish_criteria,
                            task.priority,
                            depends_on_json,
                            source_hash,
                            status,
                            int(task.done),
                            synced_at,
                            synced_at,
                        ),
                    )
                    continue

                status = row["status"]
                if status in MUTABLE_STATUSES:
                    next_status = "done" if task.done else status
                    conn.execute(
                        """
                        UPDATE tasks
                        SET description = ?, finish_criteria = ?, priority = ?, depends_on_json = ?,
                            source_hash = ?, done_from_source = ?, is_active = 1, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            task.description,
                            task.finish_criteria,
                            task.priority,
                            depends_on_json,
                            source_hash,
                            int(task.done),
                            next_status,
                            synced_at,
                            task.id,
                        ),
                    )
                elif status == "running":
                    conn.execute(
                        """
                        UPDATE tasks
                        SET source_hash = ?, done_from_source = ?, is_active = 1, updated_at = ?
                        WHERE id = ?
                        """,
                        (source_hash, int(task.done), synced_at, task.id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET source_hash = ?, is_active = 1, updated_at = ?
                        WHERE id = ?
                        """,
                        (source_hash, synced_at, task.id),
                    )

        self.archive_missing_tasks(incoming_ids, synced_at)
        self.set_system_state("task_file_last_hash", source_hash)
        self.set_system_state("task_file_last_sync_at", synced_at)
        self.set_system_state("task_file_last_error", "")
        self.recompute_states()

    def recompute_states(self) -> None:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE is_active = 1
                ORDER BY created_at ASC
                """
            ).fetchall()
            status_map = {row["id"]: row["status"] for row in rows}
            for row in rows:
                current_status = row["status"]
                if current_status in {"running", "failed", "cancelled", "done"}:
                    continue
                if row["done_from_source"]:
                    next_status = "done"
                else:
                    dependency_ids = json.loads(row["depends_on_json"])
                    deps_done = all(status_map.get(dep_id) == "done" for dep_id in dependency_ids)
                    next_status = "ready" if deps_done else "pending"
                if next_status != current_status:
                    conn.execute(
                        "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                        (next_status, utc_now(), row["id"]),
                    )
                    status_map[row["id"]] = next_status

    def pick_next_ready_task(self) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute(
                """
                SELECT * FROM tasks
                WHERE is_active = 1 AND status = 'ready'
                ORDER BY priority DESC, created_at ASC
                LIMIT 1
                """
            ).fetchone()

    def count_running_tasks(self) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM tasks WHERE status = 'running'"
            ).fetchone()
        return int(row["total"])

    def dashboard_summary(self) -> dict[str, object]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT status, COUNT(*) AS total
                FROM tasks
                WHERE is_active = 1
                GROUP BY status
                """
            ).fetchall()
        counts = {row["status"]: row["total"] for row in rows}
        return {
            "active_tasks": sum(counts.values()),
            "counts": counts,
            "task_file": self.get_task_file_state(),
        }

    def recover_orphan_run(self, run_id: int, task_id: str, note: str) -> None:
        finished_at = utc_now()
        self.finish_run(
            task_id=task_id,
            run_id=run_id,
            final_status="failed",
            exit_code=None,
            done_signal=None,
            stdout_tail="",
            stderr_tail="",
            finished_at=finished_at,
            last_error=note,
        )
        self.recompute_states()

    @staticmethod
    def row_to_dict(row: sqlite3.Row) -> dict[str, object]:
        payload = dict(row)
        payload["depends_on"] = json.loads(payload.pop("depends_on_json", "[]"))
        return payload

    @staticmethod
    def task_definition_to_json(task: sqlite3.Row) -> str:
        payload = {
            "id": task["id"],
            "description": task["description"],
            "finish_criteria": task["finish_criteria"],
            "priority": task["priority"],
            "depends_on": json.loads(task["depends_on_json"]),
            "done": task["status"] == "done",
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)


def utc_now() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
