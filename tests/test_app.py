from __future__ import annotations

import time

from fastapi.testclient import TestClient

from llm_outer_loop.app import create_app


def test_app_executes_ready_task(tmp_path) -> None:
    config_path = tmp_path / "orchestrator.toml"
    task_file = tmp_path / "task.json"
    config_path.write_text(
        """
project_dir = "."
task_file = "task.json"
database = "state.db"
run_artifact_dir = ".orchestrator"

[server]
host = "127.0.0.1"
port = 8123

[scheduler]
poll_interval_sec = 0.2
max_concurrency = 1
recovery_kill_orphans = true

[agent]
command = ["bash", "-lc", "echo running:$TASK_ID; printf done > \\"$TASK_DONE_FILE\\""]
cwd = "."
timeout_sec = 20
done_mode = "file_sentinel"
""".strip()
        + "\n",
        encoding="utf-8",
    )
    task_file.write_text(
        """
{
  "tasks": [
    {
      "id": "demo",
      "description": "执行一次示例任务",
      "finish_criteria": "写入完成信号",
      "depends_on": [],
      "priority": 10
    }
  ]
}
""".strip()
        + "\n",
        encoding="utf-8",
    )

    app = create_app(config_path)
    with TestClient(app) as client:
        deadline = time.time() + 5
        last_tasks = []
        while time.time() < deadline:
            last_tasks = client.get("/api/tasks").json()
            if last_tasks and last_tasks[0]["status"] == "done":
                break
            time.sleep(0.2)

        assert last_tasks
        assert last_tasks[0]["status"] == "done"

        runs = client.get("/api/runs?limit=5").json()
        assert runs[0]["task_id"] == "demo"
        assert runs[0]["status"] == "done"
        assert runs[0]["done_signal"]

