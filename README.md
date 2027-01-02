# RepoPilot

RepoPilot 是面向个人代码仓库的 Coding Agent：接收 bug 描述，在隔离工作区中定位、修改并测试代码，交付补丁、验证报告和执行记录。项目以可恢复执行、可靠验收和可量化评估为重点，用于个人实际开发和 AI Agent 应用工程能力展示。

当前已完成 **M0 契约与环境**（领域模型、边界协议与 `FakeModelClient`、安全配置加载、`doctor` / `fix` / `status` CLI、双 fixture 仓库与离线测试），其余执行沙箱、LangGraph 闭环与恢复能力按阶段推进中。

**已确定的技术栈**

- Python，Typer + Rich CLI。
- DeepSeek API（通过兼容 OpenAI 协议的 Python SDK 调用 Chat Completions API，`base_url="https://api.deepseek.com"`），默认模型为 `deepseek-v4-pro`（可选 `deepseek-flash`），默认开启思考模式 `thinking_mode="enabled"`，预算与账本统一按人民币（CNY，`budget_cny`）计价。
- LangGraph 负责阶段流转和 checkpoint；应用自己实现工具执行、预算和验收。
- ripgrep、文件工具、补丁工具、Git、pytest。
- Docker 执行隔离，Git worktree 分离代码变更。
- SQLite 保存业务记录，独立 SQLite checkpoint 存储保存图状态，结构化日志用于诊断与回放。

**设计文档**

- [项目架构](docs/architecture.md)：模块边界、执行图、工具协议、数据模型、恢复与预算策略。
- [开发计划](docs/development-plan.md)：分阶段学习、小练习、开发顺序、里程碑、验收条件、评估与预算安排。

项目按学习与实现交替推进，核心模块需要能独立解释、修改和排错。预计学习 50–70 小时、实现 80–110 小时、复盘与排错缓冲 20–30 小时，总计约 150–210 小时。第一步是 CLI 与测试小练习，再进入正式模块开发。

**目标使用方式**

```bash
repopilot doctor
repopilot fix --repo ./example --task "修复空输入导致的异常" --budget-cny 5
repopilot status <run-id>
repopilot resume <run-id>
repopilot report <run-id>
repopilot export <run-id> --output ./candidate.patch
```

第一版面向有可运行 pytest 测试的 Python Git 仓库，支持单任务运行。产物由用户审阅后应用；不自动合并或推送。后续通过项目 profile 支持 CMake/CTest，再按实际需求加入 tree-sitter、Skills 和 MCP。

**第一个交付目标**

在一个固定版本的 Python 示例仓库中，复现一个真实失败，生成补丁，通过预先定义的回归检查，并导出完整产物。随后扩展到任务恢复和独立验收。
