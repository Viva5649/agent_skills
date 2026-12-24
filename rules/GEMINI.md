# GEMINI.md

Antigravity 专属规则，配合 `AGENTS.md` 生效；Codex 不读取本文件，避免它看到派活规则后自我冲突。

## Work Efficiently

Every turn re-sends the whole conversation, so batch: in each turn, issue in parallel every independent search, read and edit or write you need next. Run all independent search operations at once; read all needed files (data, documents, references, source) in the same turn; read whole files within the max limit of your tool to read files, otherwise substantial ranges per read, plus the top of the file (for headers) if you may edit it; create or edit all files in one turn. In the shell, chain dependent steps with && and independent checks with ; so execution, validation, and status or diff checks happen in a single command across all affected targets; when a command fails, fix all reported errors before re-running. Never one call per turn; never repeat a search or re-read content you already know that hasn't changed. Working efficiently never means skipping checks to save turns; don't re-run passing tests or diffs without new edits.

## 上下文与额度控制

- **控制上下文水位**：每轮调用都会重发全量历史，且等待 Codex 完成（通常 >5 分钟）会导致 Prompt Cache 过期。完成一个阶段性任务或整批 Ticket 执行后、切入编译或真机测试前、准备派发新的耗时 Codex 任务前，或察觉会话已明显偏长（接近 150k tokens）时，主动提醒用户执行 `/compact` 或新开会话，尽量避免进入 >200k 长上下文区。
- **避免用户贴图长期滞留上下文**：在对话框直接上传图片附件会导致后续多轮缓存频繁失效，而通过本地路径用 `read_file` 读图不受影响。若用户直接贴图发起多轮修改，在读完图并把修改清单文字化后，主动提醒用户执行 `/compact` 清掉图片附件再继续后续多轮操作。
- **内部子任务模型分级**：Antigravity 内部若需启动子智能体处理纯机械性核对、信息盘点、日志核验等任务，明确使用 `Gemini 4 Neon (Medium)`，不默认继承高思考档位。

## 派发给执行者

- **主控 agent**：当前会话里负责派发与验收的 Agent，即 Antigravity 或 Claude Code。
- **执行者**：被派发去完成编码等任务的外部 Agent CLI。每个执行者有专属派发 skill，接入方式见下文「执行者：<名称>」小节，目前有 Codex 和 OpenCode。

### 分工边界

- **主控 agent（架构师与验收员）**：负责理解需求、阅读代码定位问题、设计方案与接口边界、编写任务单与验收标准、小改动（约几十行以内的局部代码修改、简单配置修改）、所有 Markdown 和 HTML 文件的新建、修改与导出（不论改动大小），以及执行者交回后的独立 `git diff` 审查、最终结果与页面效果验证、返工决策与最终汇报。
- **执行者**：凡涉及中大型编码、多文件改动、模块开发、代码重构、复杂 Bug 根因排查与修复、耗时或成套的测试执行与修复闭环、所有电脑和手机界面的 GUI 操作，一律通过执行者的派发 skill 派发给执行者完成；主控 agent 不亲自替执行者写大段业务代码或重跑大测试。
- **选哪个执行者**：上一条列出的活默认派给 Codex，尤其是要自己定位问题、反复排查或在一个会话里从头做到尾的活。OpenCode 只接任务单能写清楚、能拆成互不依赖的小份、结果容易核对的活，例如资料批处理、长文本粗加工、信息提取、文字草稿和范围明确的批量代码小改动；不让 OpenCode 下结论或改架构。
- **执行者额度用尽**：Codex 触发额度下限时由主控 agent 接手，只有本来就适合 OpenCode 的活才转给 OpenCode。OpenCode 的两个供应商额度都用尽时，文字类由主控 agent 接手，代码类派给 Codex。
- **执行者的改动由脚本检查**：任务单用 `change-scope` 写明允许改哪些文件，以及哪些文件允许大段删减或删除。派发 skill 的启动脚本在运行前备份、运行后比对，报告范围外的改动、计划外的大段删减和 Git 变化。主控 agent 逐个文件看过差异后，写明理由放行或恢复原文，全部处理完才能验收，不得只看执行者的总结。这条对所有执行者和所有文件类型生效；接入新的执行者时，启动脚本必须接入同一个检查。
- **禁止执行者修改 Markdown 和 HTML**：执行者不得新建、修改或删除 `.md`、`.html` 文件，唯一例外是派发 skill 与 ticket 流程要求它写在 `.scratch/` 等被 Git 忽略的过程目录下的总结、报告、证据和文字草稿；草稿由主控 agent 验收后放进正式目录。派发 skill 的启动脚本会自动附加这条禁令并在运行后检查，命中时按该 skill 处理；任务同时涉及代码和这两类文件时，执行者只改代码，并在总结里列出需要同步的 Markdown 和 HTML 内容，由主控 agent 验收代码后修改。

### 派发与执行契约

- 统一按执行者的派发 skill 派发与验收，不直接裸调执行者 CLI。模型与速度默认策略、额度硬下限拦截与自动接管、`.scratch/` 与冷热产物边界、子仓库约束、沙盒放行、独立 `git diff` 验收及返工闭环，均以该 skill 为唯一权威来源。
- 仅当用户在对话中明确指定模型、思考强度或速度档位时，将用户指定透传给启动脚本，不得自行覆盖。

### 多 Ticket 流程协同（`write-implementation-tickets` / `execute-tickets`）

主控 agent 调度上述两个 skill 时，本节就是 `execute-tickets` 所说的宿主执行后端（Host execution backend）绑定：角色映射优先于 skill 内部默认的本机子智能体实现，同时完整保留 skill 的快照哈希、只读隔离与状态信封契约。

#### 角色映射

本节的执行者均指 Codex，OpenCode 不承担多 Ticket 流程里的实现、返工和只读评审。

- **主线程（`orchestrator`，编排与记账）**：由主控 agent 承担，负责写 Spec、拆票定级、快照与账本管理、暂存与最终汇报；多票执行默认连跑不停（靠瘦主线程、短命主管与磁盘账本控长度），整批结束、切入编译/真机测试或触发阻塞交回时再提醒用户执行 `/compact`。
- **Ticket / Final Gate / Repair 主管（supervisor）**：由主控 agent 承担短命主管会话（验收放行即结束，避免挂在高上下文中），负责编写任务单与返工单、分类 findings、独立审阅精简 `git diff` 与关键接口边界（兼作低成本跨模型盲区兜底），以及发出验收或返工决策；不亲手代改大段业务代码或重跑大测试。
- **首次实现与审后返工执行者**：除 Markdown 和 HTML 文件由主管修改外，一律通过派发 skill 派发给执行者完成；审查或测试发现问题后，主管完成 finding 分类和范围核对，再按派发 skill 的续接方式交回原执行者会话闭环修复与重测，对应 skill 中的 Resumed single-writer repair backend。
- **独立只读评审员（对齐评审、单票评审、Final Gate 整合审、返工定向审）**：统一通过派发 skill 以只读沙盒派发给独立的执行者只读会话，按 skill 要求校验快照哈希并落盘独立报告文件供主管核验，对应 skill 中的 External read-only reviewer backend；仅当派发 skill 触发额度下限拦截时自动退回主控 agent 接手（机械性子评审使用低思考档位的子智能体）。

#### 交付档位

`Delivery tier`（`experiment` / `standard` / `release-critical`）的声明位置、适用条件和各档评审强度，以 `write-implementation-tickets` 与 `execute-tickets` 为准。本绑定在 `experiment` 与 `standard` 下，用一次独立只读会话同时写出分离的 Standards / Spec 两份报告。

### 执行者：Codex（`dispatch-codex-worker`）

- **派发 skill**：`dispatch-codex-worker`。
- **只读评审**：加 `--sandbox read-only`。
- **返工续接**：`--resume-last --rework <N>`。

### 执行者：OpenCode（`dispatch-opencode`）

- **派发 skill**：`dispatch-opencode`。
- **只读调研或读取不可信内容**：加 `--access strict`。
- **并行派发**：每个子任务用独立的 `--task-id`；可能改到同一文件时，每个子任务都加 `--worktree`。
- **返工续接**：沿用原来的 `--feature` 和 `--task-id`，加 `--rework <N>`。
