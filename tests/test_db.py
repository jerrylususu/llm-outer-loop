from __future__ import annotations

from llm_outer_loop.db import Database, utc_now
from llm_outer_loop.taskfile import TaskDefinition


def test_sync_and_state_recompute(tmp_path) -> None:
    db = Database(tmp_path / "state.db")
    db.init()
    db.sync_task_definitions(
        [
            TaskDefinition(
                id="a",
                description="A",
                finish_criteria="done",
                depends_on=[],
                priority=10,
            ),
            TaskDefinition(
                id="b",
                description="B",
                finish_criteria="done",
                depends_on=["a"],
                priority=5,
            ),
        ],
        source_hash="hash-1",
        synced_at=utc_now(),
    )

    task_a = db.get_task("a")
    task_b = db.get_task("b")
    assert task_a["status"] == "ready"
    assert task_b["status"] == "pending"

    run_id = db.create_run(
        task_id="a",
        run_number=1,
        prompt_snapshot="prompt",
        task_snapshot_json='{"id":"a"}',
        started_at=utc_now(),
    )
    db.finish_run(
        task_id="a",
        run_id=run_id,
        final_status="done",
        exit_code=0,
        done_signal="signal",
        stdout_tail="",
        stderr_tail="",
        finished_at=utc_now(),
        last_error=None,
    )
    db.recompute_states()

    task_b = db.get_task("b")
    assert task_b["status"] == "ready"

