from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .config import AppConfig
from .db import Database
from .orchestrator import Orchestrator
from .ui import dashboard_html


class ReplaceTaskFileRequest(BaseModel):
    content: str


def create_app(config_path: str | Path = "orchestrator.toml") -> FastAPI:
    config = AppConfig.load(config_path)
    db = Database(config.database)
    orchestrator = Orchestrator(config, db)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await orchestrator.start()
        yield
        await orchestrator.stop()

    app = FastAPI(title="LLM Outer Loop", lifespan=lifespan)
    app.state.config = config
    app.state.db = db
    app.state.orchestrator = orchestrator

    @app.get("/", response_class=HTMLResponse)
    async def dashboard() -> str:
        return dashboard_html()

    @app.get("/api/summary")
    async def summary() -> dict[str, object]:
        return db.dashboard_summary()

    @app.get("/api/tasks")
    async def list_tasks() -> list[dict[str, object]]:
        return [db.row_to_dict(row) for row in db.list_tasks()]

    @app.get("/api/tasks/{task_id}")
    async def get_task(task_id: str) -> dict[str, object]:
        task = db.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在。")
        return {
            "task": db.row_to_dict(task),
            "runs": [dict(row) for row in db.list_runs(limit=10, task_id=task_id)],
        }

    @app.post("/api/tasks/{task_id}/retry")
    async def retry_task(task_id: str) -> dict[str, str]:
        try:
            await orchestrator.retry_task(task_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "ok"}

    @app.post("/api/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict[str, str]:
        try:
            await orchestrator.cancel_task(task_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "ok"}

    @app.get("/api/runs")
    async def list_runs(limit: int = 20) -> list[dict[str, object]]:
        return [dict(row) for row in db.list_runs(limit=limit)]

    @app.get("/api/task-file")
    async def get_task_file() -> dict[str, object]:
        return orchestrator.snapshot_task_file()

    @app.post("/api/task-file/replace")
    async def replace_task_file(payload: ReplaceTaskFileRequest) -> dict[str, str]:
        try:
            await orchestrator.replace_task_file(payload.content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "ok"}

    @app.post("/api/sync")
    async def manual_sync() -> dict[str, str]:
        try:
            await orchestrator.manual_sync()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "ok"}

    return app

