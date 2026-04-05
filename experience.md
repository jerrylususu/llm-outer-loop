# Experience

- 问题：仓库中缺少 `progress.md` 和 `experience.md`，无法按协作要求持续记录。
  解决：先创建两个文件并从当前步骤开始补记。
  避免：初始化新仓库时预置这两个协作文档，避免后续步骤遗漏记录。
- 问题：`uv sync` 构建 editable 包时，`hatchling` 无法从项目名自动推断 `src/llm_outer_loop` 包路径，导致安装失败。
  解决：在 `pyproject.toml` 中显式增加 `[tool.hatch.build.targets.wheel] packages = ["src/llm_outer_loop"]`。
  避免：使用 `src` 布局且项目名与包名不一致时，初始化阶段就写明 wheel 包路径，不要依赖构建器猜测。
