---
name: dispatch-codex-worker
description: >-
  Orchestrate local OpenAI Codex CLI (`codex exec`) as a sandboxed coding worker while you act as Architect and Code Reviewer.
  Activate this skill whenever the user asks to design a plan/spec and delegate coding, refactoring, bug fixing, or secondary codebase research to Codex CLI / GPT CLI (e.g., "让 Codex 写代码", "设计方案派发给 Codex/GPT", "用架构师+Codex 模式", "delegate implementation to Codex").
---

# Codex Worker Orchestration & Review Skill

When this skill is active, operate strictly in an **Architect + Worker + Reviewer** split:

- **Your Role (orchestrator agent, in any host such as Antigravity or Claude Code)**: Chief Architect, Task Writer, and Strict Quality Gatekeeper.
- **Codex CLI's Role (`codex exec`)**: Sandboxed Implementation / Research Worker executing inside the workspace.
- **Dispatch Decision**: This skill governs tasks you have decided to delegate. Whether a task is delegated is decided by the host's routing rules (for example, project rules that let the orchestrator agent make small local edits directly); a task you handle directly under those rules does not activate this skill.
- **Hard Boundary**: From dispatch until the Stage 5 verdict closes the task (review passes, or you halt after 2 rework rounds), do **NOT** modify the business source or test files in its scope with your own file-editing tools. After the task closes, later edits to those files follow the host's routing rules again. You only author task specification files inside `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/` (default feature: `_adhoc`, and initialize Git if the user asks). All production/test code changes for the dispatched task must be performed by Codex CLI and verified by you; review findings go back to Codex through Stage 5 rework — **with one exception**: if the launcher blocks dispatch with exit code `3` because remaining Codex quota is `<= 2%`, take over and complete the task directly without interrupting the user.
- **Markdown and HTML Are Yours**: Codex must not create, modify, or delete `.md` or `.html` files. Keep them out of the `task.md` scope and edit them yourself after the code passes review, using the "Docs To Update" list in `summary.md`. Pass `--allow-doc-edits` (`-AllowDocEdits`) only when the user explicitly asks Codex to edit these files in the current conversation; the files must then also be listed in `change-scope`.
- **Changes Are Checked by a Script**: On macOS / Linux the launcher backs up the workspace before the run and compares it afterwards (`scripts/worker_guard.py`). Changes outside the contract's `change-scope`, large unplanned deletions, `.md`/`.html` edits, and Git changes end in exit code `4`, handled in Stage 4. `run-codex.ps1` only checks `.md`/`.html` files, so on Windows compare the diff with the scope yourself.
- **Out-of-Scope Edits**: If Codex changed files outside the `task.md` scope, use the guard's `restore`, which returns the exact pre-run version, or send the revert back to Codex through Stage 5 rework. Do not revert them by hand or with Git; that can overwrite the user's pre-existing uncommitted changes.

---

## Pre-Flight Check: Git Repository Baseline & Submodule Rules

`codex exec` requires a Git repository by default, and `git diff` is essential for your review gate. Before dispatching a task in a workspace:

1. Run `git rev-parse --is-inside-work-tree` (sandboxed) in the workspace.
2. **Ascend to Top-Level Host Workspace**:
   - Never store `.scratch/` or `.codex-tasks/` inside a Git submodule (such as `third_party/sub-repo/`).
   - For tasks that only edit a submodule, prefer passing the top-level host repository as `--work-dir` (`-WorkDir`) and scoping allowed file paths to the submodule in `task.md`.
   - Even if `--work-dir` points inside a submodule, `run-codex.sh` / `run-codex.ps1` automatically ascends via `git rev-parse --show-superproject-working-tree` to locate the top-level `<workspace-root>` (or accepts `--workspace-root` / `-WorkspaceRoot`) and places all `.scratch/` files there.
3. **If already a Git repo**:
   - Check `git status --short` (in both host repo and touched submodules) so you know if there are pre-existing uncommitted changes before Codex starts.
   - Note: `run-codex.ps1` / `run-codex.sh` checks `git check-ignore -q .scratch/` on `<workspace-root>` and automatically registers `.scratch/` via `git rev-parse --git-path info/exclude` if not yet ignored, so task artifacts never pollute `git status` or tracked `.gitignore`.
   - Special edge case: if the Git repo was just `git init`-ed with **zero commits** (`git rev-parse --verify HEAD` fails), ask or create an initial baseline commit first so `git diff` works cleanly.
4. **If NOT a Git repo**:
   - Ask the user whether to initialize local Git first (`git init -b main`, `git add .`, `git commit -m "chore: initial baseline"` — **recommended**), or pass `-SkipGitCheck` / `--skip-git-check` if they explicitly prefer running without Git.

---

## Artifact Layout & Hot/Cold Separation

All Codex task records live in `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/`:

```text
<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/
├── task.md                 # Task contract written before dispatch
├── summary.md              # Worker's final summary (via --output-last-message)
├── rework-1.md             # Targeted rework instructions (if Stage 4 fails)
├── rework-1-summary.md     # Rework summary
└── artifacts/              # ALL retained non-build outputs (logs, scripts, JSON, dumps, diffs, screenshots, build-manifest.json)
```

- **Feature grouping**: Match the project's feature directory under `.scratch/<feature-slug>/` when one exists; for standalone or cross-feature tasks, use `--feature _adhoc` (default).
- **Retained artifacts (`CODEX_ARTIFACTS_DIR`)**: All scripts, `results.json`, device/test logs, raw dumps (`.f32`, profiles), `.patch`/`.diff` files, screenshots, notes, and `build-manifest.json` MUST be saved inside `artifacts/`. Never use `/tmp/` paths as evidence links in `summary.md`.
- **Disposable build cache (`CODEX_BUILD_DIR`)**: Only build directories and compiled binaries (`*.o`, `*.so`, executables, `.apk` intermediates) may go into `/tmp/<repo-name>-build/<feature-slug>/<task-id>/`. When downstream tasks reuse binaries built here, record the build paths and SHA-256 digests in `artifacts/build-manifest.json`.

---

## Quota Hard Floor, Model Selection & Speed Policy

By default, launchers run with `--model gpt-6.2-sol` (`-Model gpt-6.2-sol`), `--reasoning-effort xhigh`, and `--speed-tier default` (`-SpeedTier default`), and do **not** auto-enable `fast` or `ultrafast`:

1. **Hard Quota Floor (`<= 2%`, No Bypass)**: Before launching Codex — regardless of `--model` or `--speed-tier` (even with explicit user overrides) — launchers check the newest `rate_limits` snapshot in `~/.codex/sessions/**/rollout-*.jsonl`. If either `primary` or `secondary` has `now < resets_at` and remaining quota `<= 2%`, dispatch is **hard-blocked with exit code `3`** (even if the snapshot is older than `6h`, since quota cannot recover before `resets_at`; the block lifts automatically once `now >= resets_at`). When exit code `3` occurs, you (the orchestrator agent) automatically take over and completes the task directly, noting the quota floor and reset time in the final reply.
2. **Default Model (`gpt-6.2-sol`, `xhigh` effort)**: Launchers default to `gpt-6.2-sol` with `xhigh` reasoning effort (passing `--model auto` also resolves to `gpt-6.2-sol` for backward compatibility). Explicit `--model <slug>` or `--reasoning-effort <level>` overrides when requested by the user (`override=user`).
3. **Default Speed Tier (`default`)**: Launchers default to `service_tier="default"` (passing `--speed-tier auto` also resolves to `default` for backward compatibility). Never pass `fast` or `ultrafast` unless the user explicitly asks for it in the current conversation (`override=user`).

---

## 5-Stage Delegation Lifecycle

### Stage 1: DEFINE (Research & Architecture)
1. Inspect the relevant files, types, interfaces, tests, and build scripts yourself.
2. Make all architectural and design decisions upfront (data structures, function signatures, file layout, edge cases). Do not leave architectural ambiguity for Codex to guess.
3. If user requirements are ambiguous, clarify with the user **before** writing the task contract.

### Stage 2: COMPOSE (Write Task Contract)
1. Pick the matching template from `./resources/`:
   - Feature / refactoring: [implementation-task.md](./resources/implementation-task.md)
   - Bug investigation & fix: [bugfix-task.md](./resources/bugfix-task.md)
   - Read-only exploration / second opinion: [research-task.md](./resources/research-task.md)
2. Write the filled contract to `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/task.md` (default feature: `_adhoc`, e.g. `.scratch/_adhoc/codex/001-auth-middleware/task.md`).
3. Fill in the `change-scope` block; the launcher refuses a writable run without one (exit code `2`):
   ```change-scope
   src/auth.py
   tests/**
   src/legacy.py may-shrink
   src/old.py may-delete
   ```
   One path or glob per line, relative to `<workspace-root>` (`*` stays within a directory, `**` crosses directories, a trailing `/` means everything below). `may-shrink` allows large deletions inside a file, `may-delete` allows removing it. List only what the task needs, and grant a flag only when the task really asks for that removal. A rework inherits this block unless `rework-<N>.md` has its own.
4. Keep the strict boundaries forbidding `git commit`, `git push`, `git reset --hard`, `git checkout --`, touching `.codex-tasks/`, writing `.scratch/` inside submodules, or linking `/tmp/` in `summary.md`.

### Stage 3: SPAWN (Dispatch to Local Codex CLI)
Resolve `<skill-dir>` as the directory containing this `SKILL.md` file, then invoke the launcher matching the host OS:
- **Windows (`pwsh`)**: [run-codex.ps1](./scripts/run-codex.ps1)
- **macOS / Linux (`bash`)**: [run-codex.sh](./scripts/run-codex.sh)

- **Execution Rule**: `codex` reads authentication from `~/.codex` and connects to the OpenAI API over the network. Run the launcher through your host's shell tool as an asynchronous command when the tool supports it (Antigravity `run_command`: `WaitMsBeforeAsync: 10000`; Claude Code `Bash`: `run_in_background: true`). If your shell tool sandboxes commands and the sandbox blocks network or `~/.codex` access, lift the sandbox ONLY on this dispatch command (Antigravity: `BypassSandbox: true`; Claude Code: `dangerouslyDisableSandbox: true`) while keeping your own inspection/review commands sandboxed.
- **Async Handling**: Coding tasks often take 30–180 seconds. Once the command is running in the background, **stop calling tools and wait** — the host wakes you when the background task finishes. Never poll in a loop.
- **Command Shape** (resolve `<skill-dir>` and `<workspace-abs-path>` to concrete literal paths — avoid `$(...)` or shell variables so user approval prefix-matches cleanly):

```powershell
# Windows (PowerShell) — Recommended --feature / --task-id form:
pwsh -NoProfile -ExecutionPolicy Bypass -File "<skill-dir>/scripts/run-codex.ps1" -WorkDir "<workspace-abs-path>" -Feature "<feature-slug>" -TaskId "<task-id>" -Sandbox danger-full-access

# Windows (PowerShell) — Read-only Research / Audit:
pwsh -NoProfile -ExecutionPolicy Bypass -File "<skill-dir>/scripts/run-codex.ps1" -WorkDir "<workspace-abs-path>" -Feature "<feature-slug>" -TaskId "<task-id>" -Sandbox read-only
```

```bash
# macOS / Linux (Bash) — Recommended --feature / --task-id form:
bash "<skill-dir>/scripts/run-codex.sh" --work-dir "<workspace-abs-path>" --feature "<feature-slug>" --task-id "<task-id>" --sandbox danger-full-access

# Explicit file paths (must still pass entry path guard inside <workspace-root>/.scratch/):
bash "<skill-dir>/scripts/run-codex.sh" --work-dir "<workspace-abs-path>" --task-file "<workspace-abs-path>/.scratch/<feature-slug>/codex/<task-id>/task.md" --summary-file "<workspace-abs-path>/.scratch/<feature-slug>/codex/<task-id>/summary.md" --sandbox read-only
```

Flags supported by `run-codex.ps1` (and `--kebab-case` equivalents in `run-codex.sh`):
- `-Feature "<slug>"` (`--feature`): Feature folder under `.scratch/` (defaults to `_adhoc`).
- `-TaskId "<id>"` (`--task-id`): Auto-assembles `<workspace-root>/.scratch/<feature>/codex/<task-id>/task.md`, `summary.md`, `artifacts/`, and `/tmp/<repo-name>-build/<feature>/<task-id>/`.
- `-Rework <N>` (`--rework <N>`): Switches auto-assembled paths to `rework-<N>.md` and `rework-<N>-summary.md`.
- `-WorkspaceRoot "<dir>"` (`--workspace-root`): Overrides top-level `.scratch/` host directory (otherwise ascended automatically from `-WorkDir`).
- `-TaskFile "<file>"` (`--task-file`, alias `--spec-file`) & `-SummaryFile "<file>"` (`--summary-file`): Explicit paths; guarded against `/tmp/`, `.codex-tasks/`, submodules, and outside-`.scratch/` paths unless `-AllowExternalPaths` (`--allow-external-paths`) is set.
- `-AllowDocEdits` (`--allow-doc-edits`): Permits `.md`/`.html` edits (user request only). With `run-codex.sh` they still have to be in `change-scope` and pass the deletion check. The check is off under `read-only`, and never covers files Git ignores.
- `-SpeedTier "<tier>"` (`--speed-tier`): `default` (default) | `fast` | `ultrafast` | `auto` (`auto` maps to `default`; `fast` and `ultrafast` are manual-only).
- `-WorkMode "<mode>"` (`--work-mode`): Compatibility flag (ignored under default-only speed policy).
- `-Sandbox "<mode>"` (`--sandbox`): Defaults to `danger-full-access` (`read-only`, `workspace-write`, `danger-full-access`).
- `-Model "<model-slug>"` (`--model`): Defaults to `gpt-6.2-sol` (`auto` also maps to `gpt-6.2-sol`; explicit slug overrides).
- `-ReasoningEffort "<level>"` (`--reasoning-effort`): Defaults to `xhigh` (`minimal`, `low`, `medium`, `high`, `xhigh`, `max`, `ultra`).
- `-ResumeLast` (`--resume-last`): Resumes the most recent Codex session in `-WorkDir` (use for Stage 5 rework).
- `-SkipGitCheck` (`--skip-git-check`): Allows execution outside a Git repository when explicitly requested.
- `-Image "<file-path>"` (`--image`): Attaches reference screenshot/mockup file(s) to the prompt.

Launchers export `CODEX_WORKSPACE_ROOT`, `CODEX_TASK_DIR`, `CODEX_ARTIFACTS_DIR`, and `CODEX_BUILD_DIR` into the `codex` process, and warn after execution if `summary.md` references any `/tmp/` paths.

### Stage 4: REVIEW (Strict Independent Acceptance)
**If the launcher exited with code `4`**, the change report above the final lines lists every finding. This gate exists because workers have silently cut large parts of existing files and a quick look at the summary missed it, so settle each finding on its own:

1. Read that file's part of `changes.diff` (path in the report). It holds only what changed during the run, without the user's earlier uncommitted edits.
2. Decide per file:
   - **Intended by the task**: run the printed `accept` command with a reason that names what was removed or changed and why the task needs it.
   - **Unwanted, and nothing in the file is worth keeping**: run `restore`. It puts back the exact pre-run version, including uncommitted edits, and keeps the current version under `replaced/` in the run directory.
   - **Partly wanted**: list the wrong part in the rework file (Stage 5). For `.md`/`.html`, repair it yourself with targeted edits, then `accept`.
   - **Made by the user or another process** meanwhile: leave the file alone and `accept` with that reason.
   - **Git state changed**: stop and tell the user; undoing it needs their approval.
3. The task is not done until `python3 "<skill-dir>/scripts/worker_guard.py" status --run "<run-dir>"` reports no unresolved findings. Tell the user about every restored file and every accepted deletion.

Never use `git checkout --` or `git restore` here; they also discard the user's uncommitted changes. If the report says the guard itself failed, treat nothing as checked and compare the full diff with the scope yourself. Settling findings does not count as a rework round. Then continue with the checks below.

**Never trust Codex's summary at face value.** Perform all three checks yourself (in Standard Sandbox Mode):

1. **Read Worker Summary**: Read `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/summary.md` and check `artifacts/` (and verify no dangling `/tmp/` evidence links).
2. **Inspect Actual Diffs**:
   - Run `git status --short` (in host repo and any touched submodules) to check for untracked files or unexpected deletions.
   - Run `git diff` (and read new untracked files) to review every changed line against your Stage 2 `task.md`:
     - Did Codex follow the exact architecture and interfaces?
     - Did it touch any forbidden or out-of-scope files? (List them in the rework file for Codex to revert, or `restore` them.)
     - Does every deleted line in an existing file follow from the task? The script only catches large deletions; small ones and wrong rewrites are yours to find.
     - Are error handling, types, security, and edge cases properly handled?
3. **Run Independent Verification**: Run the project's test suite, typechecker, or linter yourself to confirm everything passes cleanly.

### Stage 5: VERDICT (Approve or Rework)
- **If Review Fails**:
  1. Write concrete, actionable feedback (exact file paths, line numbers, design deviations, or compiler/test error output) to `<workspace-root>/.scratch/<feature-slug>/codex/<task-id>/rework-1.md`.
  2. Dispatch rework by re-running the launcher with `-ResumeLast` (`--resume-last`) and `-Rework 1` (`--rework 1`).
  3. Repeat Stage 4 review. Limit automatic rework to **at most 2 rounds**; if Codex still fails after 2 rounds, halt, report the exact blocker, and let the user choose: (a) approve you taking over the remaining fixes, (b) authorize one more rework round, or (c) abandon the task. Do not take over or dispatch more rework before the user chooses.
- **If Review Passes**:
  Report concisely to the user:
  1. Architectural design summary;
  2. Files created/modified by Codex and artifacts archived;
  3. Your independent review & test verification results;
  4. Remind the user that changes are ready in the working tree for their final look or `git commit`.
