# dispatch-codex-worker

**Use your orchestrator agent (in Antigravity, Claude Code, or any host that runs Agent Skills and shell commands) as Chief Architect & Code Reviewer, while delegating sandboxed implementation to your local OpenAI Codex CLI (`codex exec`) — zero MCP bridges or third-party middleware required.**

**无需任何第三方桥接插件或 MCP Server：在 Antigravity、Claude Code 等支持 Agent Skills 与 shell 命令的宿主中，由主控 agent 担任架构师与代码审查员，通过标准化任务契约指挥本地 OpenAI Codex CLI 在沙盒中写代码并完成闭环验收。**

---

## English Guide

### Why This Skill?
Different frontier models excel at different stages of software engineering. `dispatch-codex-worker` establishes a clean **Architect + Worker + Reviewer** separation inside any agent host using only native Agent Skills and `codex exec` headless mode. The host's own rules decide which tasks to delegate; small local edits can stay with the orchestrator agent.

1. **DEFINE** — The orchestrator agent explores the codebase and resolves architectural decisions upfront.
2. **COMPOSE** — The orchestrator agent writes a structured task contract (`<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/task.md`, default feature `_adhoc`) using strict scope templates.
3. **SPAWN** — `run-codex.ps1` (Windows) or `run-codex.sh` (macOS/Linux) ascends from `--work-dir` to the top-level host `<workspace-root>`, enforces the `.scratch/` entry path guard, enforces the 2% hard quota floor, resolves the model and speed tier (`--model`, `--speed-tier`), pipes the contract via UTF-8 `stdin` into `codex exec`, and captures Codex's report via `--output-last-message`.
4. **REVIEW** — The orchestrator agent independently inspects `git status`, line-by-line `git diff`, `artifacts/`, and runs local test/build suites in its own sandbox rather than trusting the worker's summary blindly.
5. **VERDICT** — Approves changes or triggers up to 2 targeted rework rounds via `codex exec resume --last` (`--rework <N>`).

```text
Main Agent (any host)                 Top-Level Workspace (.scratch/)              OpenAI Codex CLI
─────────────────────                 ───────────────────────────────              ────────────────
1. Architecture & Contract     ────>  <feature>/codex/<task-id>/task.md
2. Invoke run-codex.ps1/.sh    ────   UTF-8 stdin + CODEX_* env vars  ──────────>  codex exec
                                                                                     ├─ Edits repo files
                                                                                     ├─ Non-build evidence -> artifacts/
                                                                                     ├─ Build cache -> /tmp/<repo>-build/
                                      <feature>/codex/<task-id>/summary.md <── (-o) ─┴─ Writes structured summary
3. Independent Review Gate:
   ├─ Read summary + inspect `git diff` + verify no dangling `/tmp/` links
   ├─ Run tests / typecheck / linter
   └─ Pass -> Report to user | Fail -> `codex exec resume --last --rework <N>`
```

### Key Features
- **Zero Middleware**: Pure `SKILL.md` + native PowerShell / Bash wrappers over official `codex exec`.
- **Clean `.scratch/` & Submodule Hygiene**: Automatically ascends out of submodules via `git rev-parse --show-superproject-working-tree`, stores all task docs and retained `artifacts/` under top-level `.scratch/<feature-slug>/codex/<task-id>/`, separates disposable builds into `/tmp/<repo-name>-build/`, blocks `.codex-tasks/` or `/tmp/` task entries, and registers `.scratch/` via `git rev-parse --git-path info/exclude` without touching tracked `.gitignore`.
- **Quota Hard Floor, Auto Model & Default Speed Policy (`--model`, `--speed-tier`)**:
  - **Hard Quota Floor (`<= 2%`, no bypass)**: Before launching under any model or speed tier, if `primary` or `secondary` remaining quota is `<= 2%` prior to `resets_at`, the launcher blocks dispatch with exit code `3` (lifting automatically after reset), and the orchestrator agent takes over directly.
  - **Default Model (`gpt-6.2-sol`, `xhigh`)**: Launchers always default to `gpt-6.2-sol` with `xhigh` reasoning effort (`--model auto` also maps to `gpt-6.2-sol`). Explicit `--model <slug>` overrides.
  - Default `--speed-tier` is `default` (`service_tier="default"`, and `auto` maps to `default`). **`fast` and `ultrafast` are never enabled automatically** and are only used when explicitly requested by the user (`override=user`).
- **Change Guard** (`worker_guard.py`, macOS / Linux): Backs up the workspace before the run, then reports changes outside the contract's `change-scope`, large unplanned deletions, `.md`/`.html` edits, and Git changes with exit code `4`. Findings are accepted one by one with a reason, or restored byte for byte. Off under `read-only`. `run-codex.ps1` checks `.md`/`.html` files only.
- **Per-Task Model & Thinking Effort Control**: Dynamically override `--model` (`-Model`) and `model_reasoning_effort` (`-ReasoningEffort`) per task without mutating `~/.codex/config.toml`.
- **Session-Preserving Rework**: Failed acceptance gates resume the exact Codex session (`resume --last`) with file/line review feedback (`rework-<N>.md`).

### Prerequisites
- An agent host that loads Agent Skills and runs shell commands, such as [Google Antigravity](https://antigravity.google/) or [Claude Code](https://code.claude.com/)
- [OpenAI Codex](https://github.com/openai/codex) CLI installed and signed in (`codex login` or via the OpenAI Codex desktop app)
- `git` initialized in your target project (with at least one baseline commit for `git diff` review)
- `python3` (for `run-codex.sh` canonical path guard and quota snapshot parsing)

---

## 中文说明

### 核心设计思路
利用宿主的原生 Skill 机制，将**顶层架构设计/验收（主控 agent）**与**底层代码施工（OpenAI Codex CLI）**解耦；哪些任务派发由宿主规则决定，小范围局部修改可由主控 agent 直接完成：

1. **统一 `.scratch/` 留档与冷热分界**：所有任务单（`task.md`）、总结报告（`summary.md`）、返工单（`rework-<N>.md`）与一切非编译产物（`artifacts/`：脚本、日志、`results.json`、原始 dump、diff、截图、`build-manifest.json`）统一保存在顶层宿主工作区的 `.scratch/<feature-slug>/codex/<task-id>/`（无专题默认进 `_adhoc`）；系统 `/tmp/<repo-name>-build/<feature-slug>/<task-id>/` 仅存放编译构建缓存和编译二进制。
2. **子仓库上溯与路径硬拦截**：即使 `--work-dir` 指向 Git submodule，脚本也会自动上溯到顶层宿主仓库作为 `WORKSPACE_ROOT` 并通过 `git rev-parse --git-path info/exclude` 排除 `.scratch/`；启动前拦截位于 `/tmp/`、`.codex-tasks/`、submodule 内或 `.scratch/` 之外的任务路径，并在退出后巡检报告中的 `/tmp/` 链接。
3. **2% 额度硬下限、默认模型与默认速度档位**：启动前无论指定何种模型或速度档位，只要 `primary` 或 `secondary` 在重置前剩余额度 `<= 2%`，脚本均硬拦截派发并返回退出码 `3`（不设绕过开关，跨重置自动解禁），由主控 agent 直接接手完成任务。高于下限时，默认统一使用 `gpt-6.2-sol`（思考强度 `xhigh`；传入 `--model auto` 也映射到 `gpt-6.2-sol`）；速度默认统一使用 `default` 标准档（传入 `auto` 也映射到 `default`），**不自动启用 `fast` 或 `ultrafast`**；仅在用户显式指定时才覆盖。
4. **改动检查（`worker_guard.py`，macOS / Linux）**：运行前备份工作区，运行后列出 `change-scope` 之外的改动、计划外的大段删减、`.md` 与 `.html` 改动和 Git 变化，并返回退出码 `4`。每一项要么写明理由放行，要么恢复到运行前的内容。`read-only` 沙盒下不启用；`run-codex.ps1` 只检查 `.md` 与 `.html`。
5. **客观验收关卡（Review Gate）**：主控 agent 绝不轻信 Codex 的总结，而是亲自检查 `git diff` 并运行验证；不达标时通过 `--resume-last --rework <N>` 续接同一会话打回返工（最多 2 轮）。

---

## Repository Structure
```text
dispatch-codex-worker/
├── SKILL.md                        # Orchestration & 5-stage review protocol
├── README.md                       # Skill overview & CLI contract
├── scripts/
│   ├── run-codex.ps1               # Windows PowerShell headless launcher
│   ├── run-codex.sh                # macOS / Linux Bash headless launcher
│   └── worker_guard.py             # Change guard, identical copy in every dispatch skill
├── tests/
│   └── test_doc_gate.py            # Change guard tests for run-codex.sh (fake codex binary)
└── resources/
    ├── implementation-task.md      # Feature & refactoring task contract template
    ├── bugfix-task.md              # Root-cause & surgical bugfix contract template
    └── research-task.md            # Read-only audit & exploration contract template
```
