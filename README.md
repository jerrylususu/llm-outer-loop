# LLM Outer Loop v0

一个面向单项目的轻量编排器：围绕一份 `task.json` 持续同步任务定义、计算可执行状态、调度非交互式 agent，并通过 Web 控制台提供观察与手动干预能力。

## 当前已实现

- `task.json` 解析、字段校验、缺失依赖校验、循环依赖校验
- SQLite 状态库初始化：`tasks`、`task_runs`、`system_state`
- 同步合并逻辑：新增、更新可变任务、归档已移除任务、保留运行历史
- 状态重算：`pending`、`ready`、`running`、`done`、`failed`、`cancelled`
- 非交互式任务执行器
- 完成信号协议：`file_sentinel` 与 `stdout_marker`
- 简单调度循环：按 `priority` 降序、创建时间升序执行
- 启动恢复：发现遗留 `running` 记录时按保守策略标记为失败，可选先杀掉残留进程
- 最小 Web 控制台与 API：任务列表、运行记录、任务文件替换、手动同步、取消、重试

## 文档

- 架构与状态机见 [design.md](/home/jerrylu/code/260405-llm-outer-loop/design.md)
- 需求收敛见 [idea_clearified.md](/home/jerrylu/code/260405-llm-outer-loop/idea_clearified.md)
- 阶段拆解见 [tasks.md](/home/jerrylu/code/260405-llm-outer-loop/tasks.md)

## 快速开始

1. 安装依赖

```bash
uv sync --all-groups
```

2. 启动服务

```bash
uv run llm-outer-loop --config orchestrator.toml
```

3. 打开页面

```text
http://127.0.0.1:8000
```

仓库自带的 `orchestrator.toml` 使用一个演示命令作为默认 agent，会直接写入完成哨兵文件，便于快速验证整条链路。接入真实 agent 时只需要替换 `[agent].command` 与必要的环境变量。

## 默认配置说明

`orchestrator.toml` 支持这些核心字段：

- `project_dir`：项目目录
- `task_file`：任务文件路径
- `database`：SQLite 数据库路径
- `run_artifact_dir`：运行快照目录
- `[server].host` / `[server].port`：Web 服务监听地址
- `[scheduler].poll_interval_sec`：调度轮询间隔
- `[scheduler].max_concurrency`：最大并发
- `[scheduler].recovery_kill_orphans`：恢复时是否先终止遗留进程
- `[agent].command`：执行命令数组
- `[agent].cwd`：agent 工作目录
- `[agent].timeout_sec`：单次执行超时秒数
- `[agent].done_mode`：`file_sentinel` 或 `stdout_marker`
- `[agent].stdout_marker`：当 `done_mode=stdout_marker` 时必填
- `[agent.env]`：附加环境变量

运行时会自动注入这些环境变量给 agent：

- `PROJECT_DIR`
- `TASK_ID`
- `TASK_DESCRIPTION`
- `TASK_FINISH_CRITERIA`
- `TASK_DEPENDS_ON_JSON`
- `TASK_RUN_ID`
- `TASK_RUN_NUMBER`
- `TASK_RUN_DIR`
- `TASK_PROMPT_FILE`
- `TASK_DONE_FILE`
- `TASK_SNAPSHOT_FILE`

## `task.json` 最小格式

```json
{
  "tasks": [
    {
      "id": "task-001",
      "description": "初始化项目结构",
      "finish_criteria": "服务可以本地启动",
      "depends_on": [],
      "priority": 100,
      "done": false
    }
  ]
}
```

字段规则：

- `id`、`description`、`finish_criteria` 必填
- `depends_on` 可省略，默认 `[]`
- `priority` 可省略，默认 `0`
- `done` 可省略，默认 `false`

## API

- `GET /api/summary`
- `GET /api/tasks`
- `GET /api/tasks/{task_id}`
- `GET /api/runs?limit=20`
- `GET /api/task-file`
- `POST /api/sync`
- `POST /api/task-file/replace`
- `POST /api/tasks/{task_id}/cancel`
- `POST /api/tasks/{task_id}/retry`

## 已验证

- `uv run python -m compileall src main.py`
- `uv run pytest`

## 当前限制

- v0 只支持非交互式 agent，不包含 tmux
- v0 不包含 verifier 与鉴权
- 同 ID 且已结束的任务默认不会因替换 `task.json` 自动重置
