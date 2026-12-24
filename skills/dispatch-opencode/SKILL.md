---
name: dispatch-opencode
description: >-
  Dispatch small, well-specified jobs to a local OpenCode worker (`opencode2`, DeepSeek V4.1 Flash) and accept the results yourself: bulk text processing, rough drafts, source extraction, simple scoped code edits, and several independent subtasks in parallel.
  Use this skill whenever the user asks to hand work to OpenCode or DeepSeek (e.g., "让 OpenCode 去做", "派给 OpenCode", "用 opencode 并行跑这几个", "delegate this batch to OpenCode"), or when the host's routing rules assign a job to OpenCode. For work that needs its own investigation, long debugging, or a review verdict, use dispatch-codex-worker instead.
---

# OpenCode Worker Dispatch & Acceptance

You, the orchestrator agent, write the contract, run the launcher, and accept or reject the result. OpenCode does the legwork.

OpenCode is fast and cheap but should not make decisions. A job fits when the contract can be fully written down, splits into independent pieces, and can be checked at a glance. The host's routing rules decide whether to dispatch at all; when a job needs root-cause analysis, design choices, or a verdict, it does not belong here.

Always dispatch through the launcher. A bare `opencode2 run` skips the permission rules, the provider fallback, and the post-run checks.

## 1. Write the Contract

1. Run `git status --short` in the target repository and keep the output. You need it to tell the user's uncommitted changes from OpenCode's.
2. Pick a template:
   - Code edits: [code-task.md](./resources/code-task.md)
   - Text processing, extraction, drafts, read-only research: [draft-task.md](./resources/draft-task.md)
3. Fill it in and save it as `<workspace-root>/.scratch/<feature>/opencode/<task-id>/task.md`. Use `_adhoc` as the feature for standalone work. The workspace root is the top-level repository; for a submodule task, keep the contract in the host repository and name the submodule paths in the contract.

**Change scope**: the contract needs one `change-scope` block, or the launcher refuses to start (not needed with `--access strict`):

```change-scope
src/auth.py
tests/**
src/legacy.py may-shrink
src/old.py may-delete
```

One path or glob per line, relative to the workspace root (`*` stays within a directory, `**` crosses directories, a trailing `/` means everything below). `may-shrink` allows large deletions inside a file, `may-delete` allows removing it. List only what the task needs, and grant a flag only when the task really asks for that removal. A rework inherits the block unless `rework-<N>.md` has its own.

Settle every design decision before dispatching. OpenCode sees only the contract and the repository, not this conversation.

**Markdown and HTML**: OpenCode must not touch `.md` or `.html` files outside `.scratch/`. It writes text output as a draft in the task's `artifacts/` folder, and you move accepted content into the real file yourself.

## 2. Dispatch

Resolve `<skill-dir>` to the folder containing this file, and use literal paths so command approval can match them:

```bash
python3 "<skill-dir>/scripts/run_opencode.py" --work-dir "<workspace-abs-path>" --feature "<feature>" --task-id "<task-id>"
```

| Option | When to use it |
|---|---|
| `--access strict` | Read-only research, or any job that reads untrusted content. No shell, no files outside the project, writes only under `.scratch/`. Web tools stay available |
| `--worktree` | Parallel tasks may edit the same files. Creates a worktree from `HEAD`, so uncommitted changes are missing in it |
| `--rework <N>` | Send the task back; see section 4 |
| `--timeout-min <N>` | The job needs more or less than 30 minutes |
| `--model <provider/model#variant>` | Only when the user names a model in this conversation. Turns off the provider fallback |
| `--allow-doc-edits` | Only when the user explicitly asks OpenCode to edit `.md` or `.html` files. They must also be in `change-scope` |
| `--dry-run` | Print the command without running it |

Run it as a background command (Claude Code `Bash`: `run_in_background: true`; Antigravity `run_command`: `WaitMsBeforeAsync: 10000`), then wait for the host to wake you instead of polling. OpenCode needs the network and its own data folders. If your host's sandbox blocks them, lift the sandbox for this command only (Claude Code: `dangerouslyDisableSandbox: true`; Antigravity: `BypassSandbox: true`).

**Model**: the launcher uses DeepSeek V4.1 Flash 1214 at `max` on Alibaba Token Plan (China). When that quota runs out, it continues the same session on Alibaba (China) with the same model and effort. Tell the user when the log says `fallback provider`, because that one bills per use.

Dispatch only work that comes from the current conversation. The Token Plan terms exclude unattended scripts and scheduled batches.

### Parallel tasks

Give each task its own `task-id` and start one background command per task. Tasks that edit different files can share the checkout; the change check matches each file to the task whose scope covers it. If two tasks might edit the same file, add `--worktree` to each. Start with no more than 4 at once; the provider slows down beyond the plan's concurrency.

## 3. Accept

| Exit code | Meaning | What to do |
|---|---|---|
| `0` | Finished, checks passed | Review as below |
| `1` | OpenCode failed (login, model name, crash) | Fix the cause it prints. Do not switch providers to get around it |
| `2` | Bad arguments, missing contract, or missing `change-scope` | Correct the command or contract |
| `3` | Quota exhausted on all allowed providers | Do the task yourself and tell the user |
| `4` | The change check found something, or failed | Settle every finding first; see below |
| `5` | Time limit reached | Read the partial result, then split the task or raise the limit |
| `127` | `opencode2` is not installed | Tell the user |

The summary is OpenCode's own account, so check the work itself:

1. Read `summary.md` and the list of rejected steps in the launcher output.
2. Compare `git status --short` with the output from section 1, then read the full `git diff` and every new file. Look for files outside the contract.
3. Run the verification commands yourself. For drafts, check the item count and compare several entries with their sources.

**On exit code `4`**, the change report lists files changed outside the scope, large unplanned deletions, `.md`/`.html` edits, and Git changes. This gate exists because workers have silently cut large parts of existing files and a quick look at the summary missed it, so settle each finding on its own:

1. Read that file's part of `changes.diff` (path in the report). It holds only what changed during the run, without the user's earlier uncommitted edits.
2. Decide per file:
   - Intended by the task: run the printed `accept` command with a reason that names what was removed or changed and why the task needs it.
   - Unwanted: run `restore`. It puts back the exact pre-run version, including uncommitted edits, and keeps the current version under `replaced/` in the run directory.
   - Partly wanted: repair it with targeted edits, then `accept`.
   - Made by the user or another process meanwhile: leave the file alone and `accept` with that reason.
   - Git state changed: stop and tell the user; undoing it needs their approval.
3. The task is not done until `python3 "<skill-dir>/scripts/worker_guard.py" status --run "<run-dir>"` reports no unresolved findings. Tell the user about every restored file and every accepted deletion.

Do not use `git checkout --` or `git restore`; they also drop the user's uncommitted work. If the report says the check itself failed, treat nothing as checked and compare the full diff with the scope yourself.

The check also runs after exit codes `1`, `3`, and `5`, so settle its findings then too. It catches large deletions, not small ones or wrong rewrites; reading the diff is still your job.

**For a `--worktree` task**, the changes are in the worktree path the launcher prints. After review, bring them into the main checkout without committing:

```bash
git -C "<worktree>" add -N . && git -C "<worktree>" diff --binary HEAD > "<task-dir>/artifacts/changes.patch"
git -C "<workspace-root>" apply --3way "<task-dir>/artifacts/changes.patch"
```

`--3way` stages what it applies and may leave conflict markers; resolve those yourself. Remove the worktree with `git worktree remove --force "<worktree>"` once its changes are in the main checkout.

## 4. Rework or Finish

- **Small problem**: fix it yourself. The task is over once the launcher exits, so editing its files is safe.
- **Larger problem**: write concrete corrections (file, line, expected result) to `rework-1.md` next to `task.md`, then run the launcher with the same `--feature` and `--task-id` plus `--rework 1`. It continues the same session, worktree, and access mode.
- **Still wrong after 2 rework rounds**: the job does not suit OpenCode. Finish it yourself or move it to a stronger worker under the host's rules.

Report to the user what changed, what you verified, and any rejected or unfinished step. Leave committing to the user.

## Files

```text
<workspace-root>/.scratch/<feature>/opencode/<task-id>/
├── task.md, rework-<N>.md      # you write these
├── summary.md                  # OpenCode's final message (rework-<N>-summary.md for reworks)
├── run.json                    # session, model, exit code, rejected steps, change check run
├── events.jsonl, stderr.log    # raw output, for debugging a failed run
└── artifacts/                  # drafts, logs, evidence
```

The launcher adds `.scratch/` to `.git/info/exclude` when the repository does not ignore it yet.

## Self-Check

Run `python3 "<skill-dir>/scripts/self_check.py"` after installing on a new machine and after every OpenCode upgrade. A changed rule syntax would silently turn the permission rules off. It uses a throwaway repository, calls both providers, and takes under a minute.

The permission rules stop slips, not determined workarounds: `/usr/bin/git push` or a shell redirect into a `.md` file gets past them. The change check catches what stays local, but a push that already left the machine cannot be undone, which is why the contract and your review still matter.
