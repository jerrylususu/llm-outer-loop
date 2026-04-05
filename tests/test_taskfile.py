from __future__ import annotations

import pytest

from llm_outer_loop.taskfile import parse_task_file_text


def test_parse_task_file_rejects_cycles() -> None:
    raw = """
    {
      "tasks": [
        {
          "id": "a",
          "description": "A",
          "finish_criteria": "done",
          "depends_on": ["b"]
        },
        {
          "id": "b",
          "description": "B",
          "finish_criteria": "done",
          "depends_on": ["a"]
        }
      ]
    }
    """

    with pytest.raises(ValueError, match="依赖存在环"):
        parse_task_file_text(raw)

