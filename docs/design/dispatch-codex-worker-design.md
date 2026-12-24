# dispatch-codex-worker 设计

本 Skill 用于让主控 agent 担任架构师与代码审查员，通过标准化任务契约驱动本地 OpenAI Codex CLI（`codex exec`）在受控范围内完成编码、缺陷修复或只读调研，并执行独立闭环验收。本文面向本仓库维护者，说明设计依据、边界契约、产物治理、额度硬下限、默认模型、默认标准档位策略与验证要求；运行时操作协议见 [SKILL.md](../../skills/dispatch-codex-worker/SKILL.md)。

## 概述与定位

- **解决的问题**：直接由主控 agent 手工编写大段代码会消耗过多上下文且缺乏角色隔离，而直接裸调 `codex exec` 又容易出现任务范围模糊、过程产物散落污染仓库、子仓库误建临时目录及高耗能档位过度烧额度等问题。
- **适用边界**：用于方案已明确后的中大型实现、跨文件重构、缺陷根因修复、成套测试闭环以及只读代码审计；不用于绕过人工确认的自动提交，也不在未明确指定项目耦合时绑定特定业务仓库布局。
- **宿主无关**：Skill 以「主控 agent」指代发起派发并负责验收的角色，可在 Antigravity、Claude Code 等支持 Agent Skills 与 shell 命令的宿主中运行。异步执行、沙盒放行这类依赖宿主工具参数的操作，在 `SKILL.md` 中并列写出各宿主的对应参数，其余正文不出现宿主名称。

## 角色分工与五阶段闭环

### 职责硬边界

- **主控 agent（Architect & Reviewer）**：负责先期代码调研、架构与接口定型、撰写任务契约、执行独立 `git status` 与逐行 `git diff` 审查、自行运行测试验收、决定放行或返工，以及严格守护 Git 历史审批线。从派发起到第 5 阶段结案（验收放行，或 2 轮返工后仍未达标而停机）为止，主控 agent 除任务契约目录外不直接改动该任务范围内的业务源码或测试代码，审查发现的问题通过返工交回 Codex，结案后再修改这些文件按宿主规则处理；唯一例外是启动脚本因剩余额度 `<= 2%` 返回退出码 `3` 时，主控 agent 直接接手完成当前任务。
- **Markdown 与 HTML 归主控 agent**：Codex 不新建、修改或删除 `.md`、`.html` 文件，由主控 agent 在代码验收后按 `summary.md` 的「Docs To Update」清单修改，机制见「改动检查」。
- **范围外改动**：Codex 改动了 `change-scope` 之外的文件时，主控 agent 用 `worker_guard.py restore` 恢复到运行前的内容，或写入返工说明由 Codex 撤回。不手工还原，也不用 Git 还原，避免覆盖用户在派发前已有的未提交改动。
- **派发决策**：是否派发由宿主规则决定，例如项目规则允许主控 agent 直接完成小范围局部修改。本 Skill 只约束已决定派发的任务，主控 agent 按宿主规则直接完成的任务不启用本 Skill，也不受上述硬边界限制。
- **Codex CLI（Worker）**：仅依赖派发时提供的任务契约与工作目录上下文执行任务，在限定文件边界内修改代码、运行自测并将非编译证据落入专属产物目录。严禁擅自执行 `git commit`、`git push`、`git reset --hard` 或 `git checkout --`。

### 五阶段执行流转

1. **DEFINE（调研与定型）**：主控 agent 先读取相关源码与测试，把数据结构、签名、边界条件与自测命令提前定清，消除猜测空间。
2. **COMPOSE（编写契约）**：按任务类型选用 `implementation-task.md`、`bugfix-task.md` 或 `research-task.md` 模板，填写后写入 `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/task.md`（无归属专题使用 `_adhoc`）。
3. **SPAWN（受控派发）**：调用跨平台启动脚本 `run-codex.sh`（macOS / Linux）或 `run-codex.ps1`（Windows PowerShell）。脚本完成顶层工作区上溯、入口路径守卫、Git 忽略注册、2% 额度硬下限检查、默认模型解析、速度档位解析与环境变量注入后，以 UTF-8 无 BOM 标准输入将契约管道喂给 `codex exec`，并通过 `--output-last-message` 捕获总结到 `summary.md`。脚本支持 `--spec-file`（别名 `--task-file`，显式传入符合 `.scratch/<feature>/codex/<task-id>/...` 布局的文件时可反推 `FEATURE`、`TASK_ID` 与 `BUILD_DIR`）、`--sandbox`（默认 `danger-full-access`）、`--reasoning-effort`（默认 `xhigh`，可选 `minimal|low|medium|high|xhigh|max|ultra`）和可重复的 `--image`。
4. **REVIEW（独立验收）**：主控 agent 绝不轻信总结文本，必须独立核对 `summary.md` 与 `artifacts/`（确认无 `/tmp/` 悬空证据链接）、检查顶层仓库与子仓库的 `git status` 与完整 `git diff`，并自行复核关键验证。
5. **VERDICT（放行或返工）**：验收不通过时，将精确文件路径、行号与偏差写入 `rework-<N>.md`，通过 `--resume-last --rework <N>` 续接原 Codex 会话返工。自动返工上限为 `2` 轮；超过 `2` 轮仍未达标则立即停机，向用户汇报明确阻塞点，并给出三个选项：同意主控 agent 接手剩余修复、追加一轮返工、放弃任务。用户选择前，主控 agent 不自行接手，也不继续派发返工。

## 产物治理与冷热分界

### 顶层 `.scratch/` 统一归口

所有 Codex 任务文档与非编译保留证据统一归口在顶层宿主工作区的 `.scratch/<feature-slug>/codex/<task-id>/`（无法归属具体功能专题的零散或跨专题任务落入 `.scratch/_adhoc/codex/<task-id>/`），与专题级总规格 `.scratch/<feature-slug>/spec.md` 及拆分 ticket 目录 `.scratch/<feature-slug>/issues/` 分层共存：

```text
<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/
├── task.md                 # 派发任务契约（避免与上层 spec.md 混淆）
├── summary.md              # 最终总结报告
├── rework-<N>.md           # 返工说明（如有）
├── rework-<N>-summary.md   # 返工总结（如有）
└── artifacts/              # 一切非编译保留产物（CODEX_ARTIFACTS_DIR）
```

### 冷热唯一分界原则

以「是否为编译构建产物」作为唯一分界线，而非以文件大小分界：

| 产物类别 | 存放位置 | 注入环境变量 | 保留策略 |
| --- | --- | --- | --- |
| 顶层宿主工作区根 | `<workspace-root>` | `CODEX_WORKSPACE_ROOT` | 供脚本与任务定位宿主仓库根 |
| 任务契约与报告 | `<workspace-root>/.scratch/<feature>/codex/<task-id>/` | `CODEX_TASK_DIR` | 长期保留，供审查与交接 |
| 一切非编译产物 | `.../codex/<task-id>/artifacts/`（包括脚本、`results.json`、测试与设备日志、原始 dump、`.diff`/`.patch`、截图、分析笔记、`build-manifest.json`） | `CODEX_ARTIFACTS_DIR` | 长期保留，`summary.md` 证据链接必须指向此处 |
| 编译构建缓存 | `/tmp/<repo-name>-build/<feature>/<task-id>/`（Windows 对应系统临时目录下的 `<repo-name>-build`） | `CODEX_BUILD_DIR` | 一次性临时缓存，随时可删；跨任务复用二进制时须在 `artifacts/build-manifest.json` 留存路径与 SHA-256 |

### 子仓库解耦、路径守卫与后置巡检

1. **执行目录与留档工作区分离**：针对 Git submodule（如第三方子仓库）的任务，优先直接把顶层宿主工作区传给 `--work-dir` 并在 `task.md` 中限定允许修改的子目录文件；即使 `--work-dir` 指向 submodule 内部，启动脚本也会从 `--work-dir` 起步执行 `git rev-parse --show-toplevel` 并循环调用 `git rev-parse --show-superproject-working-tree` 上溯到最顶层宿主仓库作为 `WORKSPACE_ROOT`（支持 `--workspace-root` 显式覆盖）。非 Git 仓库配合 `--skip-git-check` 时退回使用 `WORK_DIR`。
2. **入口路径守卫（硬拦截）**：在创建输出目录和启动 `codex` 前，对规范绝对路径化的任务单与总结路径执行强制检查。除非显式传入 `--allow-external-paths`，否则任一路径命中以下情况立即报错并以非零退出：
   - 不严格位于 `<WORKSPACE_ROOT>/.scratch/` 目录树之内；
   - 位于系统临时目录（`/tmp/`、`/private/tmp/` 或 Windows 临时目录）之内；
   - 路径中存在 `.codex-tasks` 目录段；
   - 位于 `.gitmodules`、`git submodule status` 或路径下嵌套 `.git` 标记对应的子仓库之内。
3. **兼容性的 Git 排除注册**：仅针对顶层 `WORKSPACE_ROOT` 先运行 `git check-ignore -q .scratch/`；尚未被 `.gitignore` 忽略时，通过 `git rev-parse --git-path info/exclude` 解析实际排除文件路径（同时兼容未预设 `.git/info/` 目录的主仓库与 `.git` 为指向文件的子模块/worktree），自动 `mkdir -p` 父目录并写入 `.scratch/`，避免污染被追踪的 `.gitignore`。
4. **退出后置巡检**：Codex 正常生成总结报告后，脚本自动扫描正文是否残留 `/tmp/` 路径引用，命中时向标准错误流打印醒目告警，提醒审查员确认保留证据已落入 `artifacts/` 且无悬空链接。

## 改动检查

执行者可能在任务之外大段删减已有文件，而主控 agent 只看总结时容易漏掉。`scripts/worker_guard.py` 用脚本找出这类改动，对所有执行者一视同仁，也不限文件类型。`dispatch-codex-worker` 和 `dispatch-opencode` 各带一份逐字相同的副本，因为 Skill 可以单独安装；`scripts/test_worker_guard.py` 会检查两份是否一致。

### 流程

1. **`before`**：读取任务单里的 `change-scope`，记录所有文件的指纹和 Git 引用，备份有未提交改动的文件，并生成附在任务单末尾的规则。可写任务缺少 `change-scope` 时不派发，返回退出码 `2`。返工单没有自己的范围时沿用 `task.md` 的。
2. **`after`**：无论执行者成功、失败还是被中断都会运行。对比前后状态，写出 `report.json` 和只含本次改动的 `changes.diff`。有待处理项时返回 `4`，检查自身失败时返回 `2`；`run-codex.sh` 把两者都转成退出码 `4`，Codex 自身失败时保留 Codex 的退出码。
3. **`accept` / `restore` / `status`**：逐个文件写明理由放行，或恢复到运行前的内容，`status` 用来确认没有遗留。放行一次只接受一个文件，避免一条命令全部放过。恢复前先把当前版本存到 `replaced/`。

### 判定

| 类型 | 条件 |
| --- | --- |
| `out-of-scope` | 文件不在 `change-scope` 内 |
| `document` | 改动了 `.md`、`.html`，且没有 `--allow-doc-edits` |
| `deleted` | 文件被删除，且没有 `may-delete` |
| `shrunk` | 逐个改动块计算净减少的非空白字符，合计至少 300，并且达到原文的 10% 或 2000；没有 `may-shrink` |
| `rewritten` | 删除至少 50 行，并且达到原文行数的一半；没有 `may-shrink` |
| `git` | `HEAD`、分支或引用变化；后台抓取造成的远端引用更新除外 |

按改动块计算，别处新增的内容就掩盖不了删除；按字符计算，长段落被删短也能发现。低于阈值的删减和内容改错仍由主控 agent 审 diff。

### 边界

- **数据位置**：保存在 Git 公共目录的 `worker-guard/` 下，权限 0700，14 天后自动清理。放在工作区之外，`git clean`、全文搜索和 `workspace-write` 沙盒里的执行者都碰不到。
- **检查范围**：顶层工作区、`--work-dir` 所在仓库、已初始化的子仓库和本次任务的 worktree。`.scratch/` 和被 Git 忽略的文件不检查。
- **大文件**：超过 50 MB 的文件只比较大小和修改时间，在 macOS 上用 APFS 克隆备份，无法克隆时报告没有备份。
- **并行任务**：同一检出里的多个任务按各自的 `change-scope` 认领改动。已结束的任务只认领它结束时的版本，之后再被改动仍会报告。
- **不自动恢复**：用户可能在运行期间编辑同一批文件，由主控 agent 判断。
- **PowerShell**：`run-codex.ps1` 仍使用原来的 `.md`、`.html` 前后比对，不检查范围和删减。

### 接入新的执行者

把 `worker_guard.py` 复制到新 Skill 的 `scripts/`，在启动脚本里做三件事：启动前运行 `before`，把运行目录里的 `rules.md` 附到任务单末尾，结束后运行 `after` 并把非零结果转成待审状态。判定规则不需要重写。

## 额度硬下限、模型选择与速度档位策略

### 2% 额度硬下限（无绕过，自动接管）

为避免任务执行到一半断粮并保留少量应急额度，启动脚本在创建输出目录和启动 `codex` 之前，无论 `--model` 或 `--speed-tier` 为何值，均先检查 `$HOME/.codex/sessions/**/rollout-*.jsonl` 中的最新 `rate_limits` 快照：

1. **双窗口任一触线即硬拦截**：对 `primary` 与 `secondary`（如非空）分别检查，只要 `now < resets_at` 且剩余额度 `<= 2%`（常量 `QUOTA_HARD_STOP_REM = 2`），脚本立即向标准错误流输出当前剩余百分比与本地重置时间，并以退出码 `3` 终止，**不提供任何绕过开关**。
2. **重置前不因快照过期放水**：只要当前时间未越过 `resets_at`，额度不会自行回升，因此超过 `6` 小时的旧快照若已 `<= 2%` 依然保持拦截；一旦 `now >= resets_at`，拦截自动解除。
3. **自动接管**：主控 agent 收到退出码 `3` 后不打断流程，直接接手完成当前任务，并在最终回复中说明因 Codex 额度已触及 2% 下限已自动接手及预计重置时间。

### 默认模型策略（`gpt-6.2-sol` + `xhigh`）

通过 `2%` 硬下限检查后，启动脚本默认统一传入 `--model gpt-6.2-sol`（常量 `DEFAULT_MODEL="gpt-6.2-sol"`）与 `model_reasoning_effort="xhigh"`，不按周额度切换其他模型。兼容旧参数 `--model auto`，同样映射到 `gpt-6.2-sol`。仅在用户显式传入 `--model <slug>` 时覆盖默认模型（日志标 `override=user`）。

### 默认标准档位策略

`codex exec` 支持通过 `-c service_tier="<tier>"` 切换 `default`、`fast` 与 `ultrafast`。为控制额度消耗，启动脚本默认固定传入 `service_tier="default"`（兼容旧参数 `--speed-tier auto` 与 `--work-mode`，均直接落到 `default`），**不再自动启用 `fast` 或 `ultrafast`**。仅在用户在当前对话中明确要求加速时，才通过显式 `--speed-tier fast|ultrafast` 覆盖（日志标 `override=user`）。

## 维护、包内结构与外部依赖

本仓库 `skills/dispatch-codex-worker/` 是权威维护源；宿主搜索路径中的副本仅作运行使用，改动时同步更新本设计文档与包内 `SKILL.md`、`README.md`、启动脚本和模板，最后手动同步安装副本。

| 包内文件 | 职责 |
| --- | --- |
| `SKILL.md` | 角色边界、工作区上溯、冷热布局、额度与默认模型及默认标准档摘要与五阶段编排协议 |
| `README.md` | 中英文入口说明、参数契约与目录结构概览 |
| `scripts/run-codex.sh` | macOS / Linux Bash 启动器：路径组装与守卫、superproject 上溯、`info/exclude` 注册、额度拦截与默认模型、默认标准档位与 `/tmp/` 巡检 |
| `scripts/run-codex.ps1` | Windows PowerShell 对等启动器，保持全部参数、守卫、额度拦截与默认模型及默认标准档位逻辑一致；改动检查只覆盖 `.md` 与 `.html` |
| `scripts/worker_guard.py` | 改动检查：范围、大段删减、文档和 Git 变化，以及放行与恢复 |
| `tests/test_doc_gate.py` | 用模拟的 `codex` 验证 `run-codex.sh` 接入的改动检查 |
| `resources/implementation-task.md` | 新功能与重构任务契约模板（含 `CODEX_ARTIFACTS_DIR` 与 `CODEX_BUILD_DIR` 约束） |
| `resources/bugfix-task.md` | 缺陷排查与最小修复任务契约模板 |
| `resources/research-task.md` | `--sandbox read-only` 只读调研与审计任务契约模板 |

**外部依赖**：目标环境需具备 OpenAI Codex CLI（`codex` 已登录可用）、`git`、`bash` + `python3`（供 `run-codex.sh` 规范化路径并解析 JSONL），或在 Windows 环境具备 PowerShell（供 `run-codex.ps1` 运行）。脚本与契约不依赖特定主机绝对路径或业务仓库名称。

## 必要验证

每次修改 `dispatch-codex-worker` 后，按变更范围执行对应检查：

1. **可移植性与泄露核查**：扫描 `skills/dispatch-codex-worker/` 与本文档，确认不存在真实业务项目名称、私有主机绝对路径（如个人主目录硬编码路径）、真机序列号或内部接口，且各相对资源路径有效；确认 `SKILL.md`、`README.md` 与启动脚本提示语以「主控 agent」指代发起派发并负责验收的角色，宿主名称只出现在并列的宿主参数示例和兼容宿主列表中。
2. **脚本语法与路径守卫**：在 macOS / Linux 运行 `bash -n scripts/run-codex.sh`；在测试环境验证子仓库 `--work-dir` 自动上溯至顶层工作区、入口守卫拦截 `/tmp/` 与 `.codex-tasks/` 及子模块 `.scratch/`、`--allow-external-paths` 放行、缺失 `.git/info/` 时的排除注册与后置 `/tmp/` 告警。
3. **额度硬下限、模型选择与速度档位验证**：使用测试控制变量（`CODEX_SESSIONS_DIR`、`CODEX_NOW_EPOCH`、`CODEX_DRY_RUN`），验证 `primary` 或 `secondary` 在重置前剩余 `<= 2%` 时无论 `--model` 或 `--speed-tier` 为何值、也无论快照是否超过 `6` 小时均以退出码 `3` 硬拦截，且越过 `resets_at` 后自动放行；验证默认派发及 `--model auto` 在不同周额度余量与无日志场景下均输出 `--model gpt-6.2-sol` 与 `model_reasoning_effort="xhigh"`，显式 `--model <slug>` 正常覆盖并打印 `override=user`；验证默认派发及 `--speed-tier auto` 均输出 `service_tier="default"`，仅显式指定 `fast|ultrafast` 时打印 `override=user`。
4. **改动检查**：运行 `python3 -B scripts/test_worker_guard.py` 和 `python3 -B skills/dispatch-codex-worker/tests/test_doc_gate.py`。改了 `worker_guard.py` 要同步到所有派发 Skill，并一起运行 `dispatch-opencode` 的测试。
5. **真实短探针与跨平台说明**：在有可用凭据的宿主环境可执行一次 `--sandbox read-only --reasoning-effort low` 短探针确认 `-c service_tier="..."` 正常生效；在缺少 `pwsh` 的非 Windows 环境无法运行 `run-codex.ps1` 时，需明确标注 PowerShell 脚本未执行。
