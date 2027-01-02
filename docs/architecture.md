# RepoPilot 项目架构

设计日期：2026-11-04（2026-12-29 更新：模型切换为 DeepSeek API）。状态：M0 实现中。本文中的限制和阈值是初始设计参数，需要通过开发集调整。

RepoPilot 使用 DeepSeek 模型（默认 `deepseek-v4-pro`，可选 `deepseek-flash`）驱动代码定位与修改，由应用控制执行环境、状态恢复、费用和验收。核心目标是让一次修复产生可审查的 patch、可追踪的测试证据和可恢复的任务状态。

**范围与交付边界**

v0.1 支持 Python Git 仓库、用户提供的 bug 描述、预配置 pytest 检查、单任务单写者、CLI、本地 Docker、补丁导出。默认从指定 commit 或 HEAD 创建工作区；原仓库有未提交修改时明确提示这些修改未被纳入，要求用户选择已提交基线后运行，不自动 stash、reset 或覆盖。

v0.2 增加故障恢复、上下文裁剪与独立评估。v0.3 增加项目 Skills，按实际使用需求扩展 CMake/CTest 和只读 MCP 集成。第一版不实现 IDE 插件、Web 服务、自动合并 PR、任意语言环境自动配置、多 Agent 调度、向量数据库或模型训练。

**分层与依赖方向**

```mermaid
flowchart TD
    CLI[Typer 与 Rich CLI] --> APP[应用服务 RunService]
    APP --> GRAPH[LangGraph 执行图]
    GRAPH --> CTX[ContextBuilder]
    CTX --> MODEL[DeepSeek Chat 适配器]
    MODEL --> DS[DeepSeek API: deepseek-v4-pro / deepseek-flash]
    GRAPH --> TOOLS[工具调度与策略检查]
    TOOLS --> EXEC[Docker Executor]
    EXEC --> WORK[任务专属 worktree]
    GRAPH --> VERIFY[独立 VerificationService]
    VERIFY --> EXEC
    APP --> STORE[SQLite 与产物存储]
    GRAPH --> CP[SQLite Checkpointer]
    TOOLS --> STORE
    MODEL --> STORE
    VERIFY --> STORE
```

模型通过结构化工具调用提出动作，不能直接改变任务状态、预算或验收结论。LangGraph 控制阶段与循环，不使用第二套 Agent SDK runner。业务模块依赖应用自定义协议，DeepSeek 与 Docker 的具体实现位于边界适配器中。

| 模块 | 责任 | 明确边界 |
| --- | --- | --- |
| `cli` | 参数、进度、取消、查看与导出 | 不放修复逻辑；仅渲染事件 |
| `application` | 建立任务、获取运行锁、启动和恢复、整理结果 | 管理生命周期与配置优先级 |
| `orchestration` | LangGraph state、节点和条件边 | 不直接执行 shell 或调用 Git |
| `models` | DeepSeek Chat Completions 协议、工具 schema、usage、错误归类 | 默认唯一 provider（DeepSeek）；保留窄适配接口 |
| `context` | 仓库概览、证据选择、日志裁剪、阶段摘要 | 全量历史与每次送入模型的上下文分开 |
| `tools` | 参数验证、权限检查、去重、读写与命令工具 | 副作用前先记账，结果后再推进图 |
| `workspace` | worktree、基线、内容哈希、变更清单、补丁导出 | Git 元数据由宿主程序管理 |
| `sandbox` | 容器、资源限制、进程管理、超时终止 | 不接收模型 API key；不管理预算 |
| `verification` | 基线检查、回归检查、独立验收、证据绑定 | 不用模型自述作为通过依据 |
| `storage` | runs、events、operations、usage、artifact 索引 | checkpoint DB 与业务 DB 分离；跨库恢复需要对账 |
| `evals` | 固定任务、隐藏验收、对照实验、故障注入 | 隐藏测试与预期补丁不进入 Agent 工作区 |

**执行状态图**

```mermaid
flowchart TD
    P[prepare 环境与基线] --> B[baseline 原有检查]
    B --> C[build_context]
    C --> M[model_step]
    M -->|工具调用| T[execute_tools]
    T --> C
    M -->|请求验收| V[verify 冻结候选版本]
    V -->|失败且仍有预算| C
    V -->|通过或达到停止条件| F[finalize]
    M -->|无法继续| F
```

所有外部调用前执行取消、时间、预算与次数检查。任一节点可能转入暂停、需要用户处理或终止；图递归限制仅是最后保护，另设明确业务计数器。

1. `prepare`：确认 Git 基线、持久化配置、创建 worktree、准备镜像与运行锁。镜像准备属于单独的环境步骤，不让模型在宿主安装依赖。
2. `baseline`：在未修改的版本上运行固定检查，记录原有失败、测试收集数、版本与日志。依赖缺失归类为环境错误。没有可复现失败的任务仍可形成候选补丁，但报告要标明复现证据不足。
3. `build_context`：提供任务、约束、仓库概览、已定位证据、最近工具结果和剩余预算。
4. `model_step`：调用模型；将完整返回协议项持久化，再决定执行工具、请求验证或结束。只收到自然语言“完成”时，仍由应用触发验证。
5. `execute_tools`：先校验并记录 operation，再执行；结果持久化完成后向 LangGraph 返回。v0.1 对修改和命令串行执行，即使一次响应包含多个调用。
6. `verify`：冻结候选内容哈希，在独立容器中运行固定验收；失败证据反馈给模型，最多允许配置的修复轮数。验证期间禁止继续修改候选版本。
7. `finalize`：不依赖额外模型调用即可生成 patch、机器可读报告、人工报告和事件导出；释放运行锁，保留失败现场。清理通过独立显式命令执行。

执行状态采用 `queued / running / paused / needs_attention / finished / failed`。完成结果另设 `passed_checks / candidate_only / unresolved / budget_exhausted / cancelled / environment_error`，避免把“流程结束”与“问题解决”混为一谈。

`passed_checks` 只表示声明的检查通过，并附测试范围；公开评估中的 `resolved` 必须由隐藏验收判定。测试通过不等于对任意需求的正确性证明。

**模型协议与工具契约**

默认模型为 `deepseek-v4-pro`（支持配置切换 `deepseek-flash` 用于低成本冒烟测试），默认开启思考模式 `thinking_mode="enabled"`（可显式切换 `"disabled"`）。通过兼容 OpenAI 协议的 Python SDK 指定 `base_url="https://api.deepseek.com"` 调用 DeepSeek Chat Completions API（凭据通过宿主环境变量 `DEEPSEEK_API_KEY` 读取），使用 `extra_body={"thinking": {"type": ...}}` 控制思考模式。实现时锁定经过验证的 SDK 版本与依赖，不猜测尚未验证的参数。[DeepSeek API 文档](https://api-docs.deepseek.com/)

应用内部协议草案：

```python
class ModelClient(Protocol):
    async def respond(self, request: ModelRequest) -> ModelTurn: ...


class Executor(Protocol):
    async def run(self, request: CommandRequest) -> CommandResult: ...


class Tool(Protocol):
    async def execute(self, context: ToolContext, arguments: dict) -> ToolResult: ...
```

`ModelTurn` 包含 response_id、供应商返回的协议消息项（含 `reasoning_content`）、tool_calls、usage、finish 状态和可公开展示的文本。后续请求保留所需消息项及 `tool_call_id` 对应关系，不能只保留最终文本；尤其在 DeepSeek 思考模式开启且存在工具调用时，同一轮工具循环中必须将 assistant 消息的 `reasoning_content` 原样回传给 API，避免服务端报 400 错误。推理内容按协议持久化用于回放与排错，不作为业务判定依据。

持久化本地协议记录用于恢复；provider response_id 只是关联信息，Chat Completions 为无状态调用，完整上下文由应用本地维护。任何上下文裁剪必须保持工具调用与结果成对，不能切断未完成的调用。

| 初始工具 | 主要参数 | 行为 |
| --- | --- | --- |
| `list_files` | glob、limit | 遵守排除规则，返回相对路径 |
| `search_code` | query、paths、limit | 容器内 ripgrep；限制输出长度，返回位置 |
| `read_file` | path、start_line、end_line | 路径解析与符号链接检查，禁止越出任务目录 |
| `apply_patch` | patch、expected_hashes | 原文件哈希前置校验，拒绝路径穿越和受保护文件修改 |
| `run_command` | argv、cwd、timeout | 只在受限容器内运行；第一版优先命令 profile，无宿主 shell |
| `run_checks` | check_profile、test_selectors | 运行配置的开发检查，输出结构化结果与日志引用 |
| `get_diff` | paths | 宿主受控 Git 适配器生成变更，不允许修改 Git 元数据 |
| `request_verification` | summary | 请求进入验收阶段；是否通过由 verification 判定 |

`ToolResult` 统一包含 operation_id、status、summary、artifact_refs、exit_code（适用时）、truncated、duration_ms 和 workspace_digest。完整日志落盘，模型只接收有界摘要，需要时按段读取。日志和源码均作为不可信内容，不允许其中的指令扩大权限。

**工作区与容器边界**

每次任务从固定 commit 创建独立 detached worktree。v0.1 要求无 submodule，不支持 Git LFS 外部资源的自动获取。原 checkout 保持不变，任务工作区和生成文件持续保存到用户明确清理为止。

容器仅挂载任务 worktree 和必要的任务 scratch 目录；worktree 根 `.git` 文件用只读占位文件遮蔽，宿主 Git 目录、Docker socket、用户 home、运行数据库、API key、SSH 凭据都不挂载。全部路径工具校验规范化路径、符号链接与越界访问。宿主读取容器生成的文件时同样要验证，不能只信任工具输入。

默认非 root、去除 capabilities、禁止提权、只读容器根文件系统、可写 `/tmp` 与工作区，设置 CPU、内存、PID 和命令超时限制。控制进程退出后，恢复逻辑先检查遗留容器和进程，不能同时重跑旧命令。Docker 提供执行隔离但不被宣称为可抵御任意恶意代码的完整安全边界；MVP 面向用户信任的个人仓库。

环境准备与修复执行分离：用户选择受控 image/profile，构建依赖镜像时可启用网络，记录锁文件与 image digest；修复容器默认无网络。Python 构建、导入和测试同样可能执行仓库代码，必须在容器内完成。

原仓库配置和仓库说明是输入材料；预算、挂载、网络和验收命令由用户配置决定。初次导入仓库 profile 时展示有效命令；后续任务固定其哈希。Agent 不能修改这些配置来绕过验收。

**数据模型与本地目录**

运行数据存放在用户数据目录，默认可选 `~/.local/share/repopilot`，支持 `REPOPILOT_DATA_DIR` 覆盖；不写进目标项目源码。目录示意：

```text
repopilot-data/
  state.sqlite                  # 业务事实、操作与费用账本
  checkpoints.sqlite            # LangGraph 状态
  runs/<run-id>/
    config.json                 # 生效配置，不含密钥
    transcript.jsonl            # API 协议记录，按权限保管
    artifacts/                  # 完整日志、哈希快照、测试结果
    candidate.patch
    report.json
    report.md
  worktrees/<run-id>/
```

| 实体 | 关键字段 |
| --- | --- |
| `runs` | run_id、repo、base_sha、status、outcome、config_hash、environment_digest、created_at |
| `operations` | operation_id、run_id、call_id、kind、args_hash、pre_digest、post_digest、status、result_ref |
| `model_calls` | request_id、response_id、model、thinking_mode、input/output/cached usage、reservation、actual_cost、pricing_version、status |
| `events` | event_id、run_id、sequence、kind、payload_ref、timestamp |
| `artifacts` | artifact_id、run_id、type、path、sha256、bytes |
| `verifications` | verification_id、run_id、candidate_digest、profile_hash、environment_digest、results_ref、verdict |

LangGraph state 保存 run_id、当前阶段、协议记录引用、待执行调用、证据引用、轮数和最后已对账 operation_id。费用最终以账本为准，state 内的展示值只是投影，不能在恢复时覆盖账本。

Checkpointer 负责一次任务的图状态恢复；跨任务的项目知识属于独立 store。v0.1 只使用 checkpoint 和结构化项目配置，暂不自动积累跨任务“记忆”，避免未经验证的结论反复污染任务。[LangGraph 持久化文档](https://docs.langchain.com/oss/python/langgraph/persistence)

SQLite 开启事务、外键、WAL 与 busy timeout，v0.1 限制一个活跃任务写者。业务记录与 events 在同一个事务提交；JSONL 是可重新导出的日志，不作为第二份事实源。跨业务库、checkpoint 库与文件系统不承诺原子事务，依靠 operation 账本与哈希对账恢复。

**恢复协议**

一次副作用操作按 `prepared → running → succeeded / failed / uncertain` 记录。operation_id 在调用被接受时确定并持久化，节点重放时沿用原 ID；一个节点只执行一个可记录的外部副作用。[LangGraph 容错机制](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)

| 中断位置 | 恢复动作 |
| --- | --- |
| 意图已保存，动作尚未开始 | 检查前置哈希后执行 |
| 动作完成，结果和 checkpoint 都已保存 | 直接复用结果 |
| 动作完成并有账本结果，但 checkpoint 未更新 | 从账本恢复结果并推进图，不重复执行 |
| 文件已经修改，账本结果未保存 | 对照预期前后哈希；完全匹配目标才补记成功，否则暂停核对 |
| 测试进程正在运行 | 查找本任务容器与进程；接管或终止后确认环境，再决定重试 |
| 不确定任意命令是否完成 | 标记 uncertain；不笼统自动重跑 |
| API 请求超时，未获得 usage | 保留费用预留，记录未知调用；能查询结果则对账，不能则不当作免费失败 |
| worktree 被外部修改或环境改变 | needs_attention；不把旧测试结论用于新版本 |

只读工具可以有界重试；测试仅在已停止旧进程并清理隔离环境后重试。文件操作以预期哈希实现幂等。无法跨外部系统保证 exactly-once；对不能确定的副作用显式暂停。

**预算与循环限制**

初始默认配置为每任务 ¥5（人民币）、最多 20 次模型调用、60 次工具调用、3 轮修复后验证、总时长 20 分钟。模型单次最大输出建议初值 4096 token，需观察截断率再调整；不能把低输出上限造成的失败误判为模型能力不足。命令默认超时 120 秒，固定测试 profile 可设更长上限。

每次模型请求前，按输入 token、当前定价（含 DeepSeek 峰谷时段与缓存命中规则）、最大输出保守预留费用；账本检查任务和月度上限后原子预留。返回 usage 后用实际费用结算；reasoning token 如已计入 output 总量，不能重复加价。金额统一以人民币（CNY）计价，使用 Decimal 或整数微元。

如果无法得到可靠输入计数或保守上界，不声称绝对金额硬上限；使用安全余量和次数限制，并在报告中区分实际、估算、未结算费用。处理中请求可能已产生费用，停止只阻止下一次请求。未知费用保持预留，应用账本也无法覆盖用户通过其他程序消耗的账户额度。

同一工具参数和工作区版本反复得到相同失败、没有新证据时触发无进展检测。预算耗尽仍使用确定性代码导出报告与补丁，恢复必须由用户显式增加预算，不能偷偷重置累计花费。

**上下文策略**

先使用 ripgrep 和按行读取建立基线；不把整个仓库送入模型。上下文由固定约束、任务、仓库概览、关键证据、最近交互和结构化进度组成。文件证据带路径、行号与内容哈希，代码变动后失效或重读。完整日志只存一次，模型按需取片段。

超出可配置工作上下文预算时，先裁剪重复日志和过期片段；再保留事实、失败尝试、待办和证据引用形成摘要。摘要不会替代原始记录。模型生成的摘要属于有成本的调用，也纳入账本。上下文优化在基线评估建立后加入，单独测量收益。

**验收与评估隔离**

开发阶段 `run_checks` 的测试结果可以反馈给 Agent。最终 verifier 在冻结候选版本的独立容器中执行用户指定的固定检查，记录测试收集数、跳过数、退出码和运行环境，防止“没有运行任何测试却通过”。

原有测试与配置从基线提取，Agent 新增测试单独记录；修改或删除既有测试不直接计为修复成功。个人使用可以接受经过审阅的测试变更，但报告需要显式列出。基线已有失败与本次引入的回归分开统计。

评估系统将候选补丁应用到新鲜基线 checkout，只允许预定义修改范围，注入 Agent 从未看见的验收测试；隐藏测试结果不反馈给同一次评分任务继续修复。预期补丁、验收文件和标签存储在工作区之外。可信验收 runner 在容器外收集结果，不信任 Agent 自己写的报告。

最终产物至少包含 candidate.patch、report.json、report.md、执行事件、基线与候选测试日志。补丁必须包含新增、删除、二进制变更的显式处理和未跟踪文件清单；不能仅用普通 git diff 而漏掉新文件。每个结论关联候选内容哈希和环境 digest。

**目标代码目录**

```text
src/repopilot/
  cli.py
  application/       # run, resume, report, export
  domain/            # Run, Operation, ToolResult, VerificationResult
  orchestration/     # graph, state, nodes, routing
  models/            # protocol, deepseek_chat, usage
  context/           # builder, evidence, compaction
  tools/             # registry, schemas, files, search, patch, commands
  workspace/         # git, snapshots, export
  sandbox/           # executor protocol, docker implementation
  verification/      # baseline, checks, verdict
  storage/           # migrations, repositories, events, artifacts
  budgets/           # reservation, pricing, limits
  profiles/          # python_pytest; later cpp_cmake
tests/
  unit/
  integration/
  recovery/
  fixtures/
evals/
  manifests/
  runner/
  reports/
docker/
docs/
```

依赖建议为 Python 3.12 起步、uv 管理并锁定依赖、Pydantic 数据契约、pytest 验证、Ruff 静态检查。具体版本由首阶段兼容性验证确定。首个集成目标是本机 Docker Desktop 与 Linux 容器；明确记录 CPU 架构，评估不混用 arm64 与 amd64 的时延结果。
