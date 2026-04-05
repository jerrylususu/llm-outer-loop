from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json


@dataclass(slots=True)
class TaskDefinition:
    id: str
    description: str
    finish_criteria: str
    depends_on: list[str]
    priority: int = 0
    done: bool = False

    def to_record(self) -> dict[str, object]:
        return asdict(self)


def parse_task_file_text(raw_text: str) -> tuple[list[TaskDefinition], str]:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"task.json 不是合法 JSON：{exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("task.json 顶层必须是对象。")
    raw_tasks = payload.get("tasks")
    if not isinstance(raw_tasks, list):
        raise ValueError("task.json 必须包含 tasks 数组。")

    definitions: list[TaskDefinition] = []
    seen_ids: set[str] = set()
    for index, raw_task in enumerate(raw_tasks):
        if not isinstance(raw_task, dict):
            raise ValueError(f"tasks[{index}] 必须是对象。")

        task_id = raw_task.get("id")
        description = raw_task.get("description")
        finish_criteria = raw_task.get("finish_criteria")
        depends_on = raw_task.get("depends_on", [])
        priority = raw_task.get("priority", 0)
        done = raw_task.get("done", False)

        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError(f"tasks[{index}].id 必须是非空字符串。")
        if task_id in seen_ids:
            raise ValueError(f"任务 ID 重复：{task_id}")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"tasks[{index}].description 必须是非空字符串。")
        if not isinstance(finish_criteria, str) or not finish_criteria.strip():
            raise ValueError(f"tasks[{index}].finish_criteria 必须是非空字符串。")
        if not isinstance(depends_on, list) or not all(isinstance(item, str) and item.strip() for item in depends_on):
            raise ValueError(f"tasks[{index}].depends_on 必须是字符串数组。")
        if not isinstance(priority, int):
            raise ValueError(f"tasks[{index}].priority 必须是整数。")
        if not isinstance(done, bool):
            raise ValueError(f"tasks[{index}].done 必须是布尔值。")
        if task_id in depends_on:
            raise ValueError(f"任务 {task_id} 不能依赖自己。")

        seen_ids.add(task_id)
        definitions.append(
            TaskDefinition(
                id=task_id,
                description=description.strip(),
                finish_criteria=finish_criteria.strip(),
                depends_on=list(depends_on),
                priority=priority,
                done=done,
            )
        )

    id_set = {task.id for task in definitions}
    for task in definitions:
        missing = sorted(dep for dep in task.depends_on if dep not in id_set)
        if missing:
            raise ValueError(f"任务 {task.id} 依赖不存在：{', '.join(missing)}")

    _validate_no_cycles(definitions)
    source_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    return definitions, source_hash


def task_file_to_pretty_json(definitions: list[TaskDefinition]) -> str:
    return json.dumps({"tasks": [item.to_record() for item in definitions]}, ensure_ascii=False, indent=2) + "\n"


def _validate_no_cycles(definitions: list[TaskDefinition]) -> None:
    graph = {task.id: task.depends_on for task in definitions}
    visiting: set[str] = set()
    visited: set[str] = set()

    def dfs(node: str) -> None:
        if node in visited:
            return
        if node in visiting:
            raise ValueError(f"任务依赖存在环：{node}")
        visiting.add(node)
        for dep in graph[node]:
            dfs(dep)
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        dfs(node)

