# Experience

- 问题：仓库中缺少 `progress.md` 和 `experience.md`，无法按协作要求持续记录。
  解决：先创建两个文件并从当前步骤开始补记。
  避免：初始化新仓库时预置这两个协作文档，避免后续步骤遗漏记录。
- 问题：`uv sync` 构建 editable 包时，`hatchling` 无法从项目名自动推断 `src/llm_outer_loop` 包路径，导致安装失败。
  解决：在 `pyproject.toml` 中显式增加 `[tool.hatch.build.targets.wheel] packages = ["src/llm_outer_loop"]`。
  避免：使用 `src` 布局且项目名与包名不一致时，初始化阶段就写明 wheel 包路径，不要依赖构建器猜测。
- 问题：用户要求使用 `codex --yolo`，但本机 `codex` CLI 没有 `--yolo` 别名，只有更明确的 `--dangerously-bypass-approvals-and-sandbox`。
  解决：改用等价的全自动无审批参数，并在演示文档中显式说明参数映射关系。
  避免：集成外部 CLI 前先跑 `--help` 确认真实参数名，再把语义相同的替代参数写进配置或文档。
- 问题：把 `uvx showboat init` 和后续 `note` 并行执行时，后者可能在文件真正落盘前运行，造成“文件不存在”的假失败。
  解决：对同一份 showboat 文档的依赖性操作改为串行执行。
  避免：凡是会顺序修改同一文件的 `showboat` 子命令，都不要并行发起。
- 问题：用 `nohup uv run llm-outer-loop ... &` 启动演示服务时，后台进程没有稳定脱离父 shell，导致服务很快消失，API 连接被拒绝。
  解决：改用 `setsid bash -lc 'exec uv run ...'` 启动，让 `uv` 进程可靠地成为独立后台服务。
  避免：需要跨步骤保活的后台服务，优先使用 `setsid + exec` 或等效的真正脱离方式，不要只依赖 `nohup`。
