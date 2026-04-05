# 具体方案设计

## 1. 设计目标

设计一个面向单个项目的轻量编排器：

- 输入是一份 `task.json`
- 编排器持续同步任务定义到本地状态库
- 调度器每次只挑选一个可执行任务交给 agent
- 任务执行和任务编辑可以并行
- 即使 `task.json` 被整体替换，也不会丢失历史运行记录

## 2. 总体架构

### 2.1 核心组件

#### `task.json`

用户或 LLM 维护的任务定义文件，表达“当前希望存在的任务集合”。

#### `state.db`

编排器自己的 SQLite 状态库，保存：

- 任务当前状态
- 任务定义版本
- 每次执行的快照
- 日志摘要
- 进程状态

`state.db` 才是运行时真相源；`task.json` 只是外部输入。

#### 调度循环

持续执行以下动作：

1. 读取并同步 `task.json`
2. 找出可执行任务
3. 按并发限制挑选任务
4. 启动 agent 执行
5. 收集完成信号和退出状态
6. 更新数据库

#### Web 控制台

提供最小观察与手动干预能力：

- 查看任务列表与状态
- 查看最近执行记录
- 终止运行中的任务
- 重试失败任务
- 粘贴并替换 `task.json`

## 3. 技术选型

### 后端

- Python
- `uv`
- FastAPI
- SQLite

原因：

- 与项目约束一致
- 子进程管理、文件监听、SQLite 操作都比较直接
- FastAPI 适合本地控制面和简单 API

### 前端

首版建议：

- FastAPI 模板 + 极简前端
- 或 React/Vite 做一个薄页面

v0 不追求前端复杂度，重点是把编排和状态模型做稳。

## 4. 数据模型

## 4.1 `task.json` 建议结构

```json
{
  "tasks": [
    {
      "id": "task-001",
      "depends_on": [],
      "priority": 100,
      "description": "初始化项目结构并跑通最小可运行版本",
      "finish_criteria": "项目可以本地启动，并有最小 README",
      "done": false
    }
  ]
}
```

### 字段说明

- `id`
  - 任务唯一标识
- `depends_on`
  - 依赖任务 ID 数组
- `priority`
  - 数值越大优先级越高
- `description`
  - 任务描述
- `finish_criteria`
  - 完成标准
- `done`
  - 可选字段
  - 如果外部任务生成器明确标记已完成，可作为同步输入之一

### v0 不建议加入的字段

- 复杂 agent 覆盖配置
- verifier 配置
- tmux 配置
- 审批流配置
- 多角色 workflow 配置

这些都会让 `task.json` 很快膨胀。

## 4.2 SQLite 最小表结构

### `tasks`

记录当前任务的最新定义与调度状态。

建议字段：

- `id`
- `description`
- `finish_criteria`
- `priority`
- `depends_on_json`
- `source_hash`
- `status`
- `retry_count`
- `last_error`
- `created_at`
- `updated_at`

其中 `status` 取值建议为：

- `pending`
- `ready`
- `running`
- `done`
- `failed`
- `cancelled`

### `task_runs`

记录每次执行尝试。

建议字段：

- `id`
- `task_id`
- `run_number`
- `status`
- `prompt_snapshot`
- `task_snapshot_json`
- `pid`
- `exit_code`
- `done_signal`
- `stdout_tail`
- `stderr_tail`
- `started_at`
- `finished_at`

这里的 `task_snapshot_json` 很关键。  
任务一旦开始执行，就把执行时看到的任务定义冻结下来，后续 `task.json` 再怎么变，也不影响这次执行语义。

### `system_state`

保存一些全局运行状态。

建议字段：

- `key`
- `value`

可能包括：

- 当前 `task.json` 最近一次同步时间
- 当前 `task.json` 最近一次内容哈希
- orchestrator 启动时间
- 恢复扫描结果

## 5. 状态流转

## 5.1 任务状态

### `pending`

任务存在，但依赖尚未满足。

### `ready`

任务依赖已满足，可以被调度。

### `running`

任务正在执行中。  
进入该状态后，该任务本轮执行使用的定义被冻结到 `task_runs.task_snapshot_json`。

### `done`

任务完成。  
v0 中默认信任 agent 的完成信号。

### `failed`

任务执行失败，且未被自动转回 `ready`。

### `cancelled`

任务被人工停止或逻辑取消。

## 5.2 基本状态迁移

- `pending -> ready`
  - 所有依赖任务都已完成
- `ready -> running`
  - 被调度器选中并成功启动 agent
- `running -> done`
  - 收到完成信号且进程结束符合预期
- `running -> failed`
  - 进程异常退出、超时、缺少完成信号
- `running -> cancelled`
  - 用户手动终止
- `failed -> ready`
  - 用户手动重试，或自动重试策略允许

## 6. `task.json` 同步与合并规则

## 6.1 核心原则

整体替换 `task.json` 时，不直接覆盖数据库，而是执行一次同步合并。

### 原则 1：未运行任务可以被更新

对于 `pending` 和 `ready` 任务：

- 允许更新描述
- 允许更新依赖
- 允许更新优先级
- 允许被删除
- 允许新增

### 原则 2：运行中的任务不可原地改内容

对于 `running` 任务：

- 保留当前执行
- 不应用任务定义更新到当前 run
- 如新 `task.json` 中删除该任务，也不立即中断正在执行的 run

若需要停止，必须通过显式终止操作。

### 原则 3：已结束任务不原地覆盖历史

对于 `done` / `failed` / `cancelled` 任务：

- 默认保留历史状态
- 若新 `task.json` 中再次出现同 ID 任务，视为需要显式规则处理

v0 建议：

- 同 ID 且已结束时，不自动重置
- 由用户通过 API/UI 触发“重置为新任务”

这样行为更可预期。

## 6.2 替换 `task.json` 的流程

1. 接收整份新内容
2. 解析 JSON
3. 校验字段与依赖合法性
4. 计算文件哈希
5. 对比数据库中的当前任务集
6. 更新可更新任务
7. 标记删除项
8. 重新计算 `pending` / `ready`
9. 写入同步事件日志

## 7. 调度循环

## 7.1 主循环

建议每轮执行：

1. 同步 `task.json`
2. 重新计算任务状态
3. 检查当前运行数是否达到并发上限
4. 若未达到，挑选一个最高优先级的 `ready` 任务
5. 生成 prompt
6. 启动 agent 子进程
7. 记录 `task_run`
8. 轮询运行状态
9. 回收结束的任务进程

## 7.2 调度策略

v0 直接使用简单策略：

- 先看是否 `ready`
- 再按 `priority` 降序
- 同优先级按创建时间升序

避免过早引入复杂打分器。

## 8. Agent 执行模型

## 8.1 范围

v0 只支持非交互式 agent。

例如：

- `codex -p ...`
- 自定义 CLI 执行器

## 8.2 Agent Profile

建议支持一个很薄的配置结构：

- `command`
- `args`
- `env`
- `cwd`
- `timeout_sec`
- `done_mode`

其中 `done_mode` 在 v0 建议至少支持：

- `stdout_marker`
- `file_sentinel`

### 为什么即使没有 verifier 也要有完成信号

因为需要区分：

- agent 正常结束且确认完成
- agent 只是退出了，但没有明确表示完成

这不是 verifier，而是最小执行协议。

## 8.3 Prompt 组成

任务执行 prompt 至少应包含：

- 项目路径
- 当前任务 ID
- 任务描述
- 完成标准
- 依赖任务摘要
- 输出完成信号的要求

后续可再加：

- 最近失败原因
- 最近运行摘要
- 当前 `task.json` 摘要

## 9. 重启恢复

## 9.1 恢复目标

编排器进程意外退出后，重新启动时应尽量恢复到一致状态。

## 9.2 恢复逻辑

启动时执行：

1. 打开 `state.db`
2. 查找 `running` 的 `task_runs`
3. 根据记录的 `pid` 检查进程是否仍存在
4. 若进程仍存在，则重新接管监控
5. 若进程不存在，则按无完成信号失败处理
6. 重新计算任务状态

### v0 的保守策略

若无法确认一个 `running` 任务是否真的完成，默认转为 `failed`，等待人工重试。  
这样比误判为完成更安全。

## 10. Web 控制台与 API

## 10.1 页面能力

首版页面建议只做：

- 任务列表
- 状态过滤
- 当前运行任务
- 最近执行记录
- 日志尾部查看
- 手动 stop
- 手动 retry
- 粘贴替换 `task.json`

## 10.2 API 最小集合

### `GET /api/tasks`

返回当前任务状态列表。

### `GET /api/tasks/{id}`

返回单个任务详情与最近运行记录。

### `POST /api/tasks/{id}/retry`

把失败任务重新置为 `ready`。

### `POST /api/tasks/{id}/cancel`

终止运行中的任务。

### `GET /api/runs`

查看最近运行记录。

### `POST /api/task-file/replace`

用整份 JSON 替换当前 `task.json`，后端执行同步合并。

## 11. 后续扩展

这些不进入 v0，但设计时应避免把路堵死：

- 自动 planner 轮次，由 LLM 定期重写 `task.json`
- verifier
- tmux 交互式模式
- token 鉴权
- 更丰富的 agent profile
- Git 分支或 worktree 辅助能力
