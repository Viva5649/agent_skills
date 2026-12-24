#!/usr/bin/env python3
"""Dispatch one task contract to a local OpenCode worker and check what it did.

Exit codes:
  0  finished, checks passed
  1  OpenCode failed (auth, unknown model, crash, ...)
  2  bad arguments or workspace
  3  quota exhausted on every allowed provider; the orchestrator agent takes over
  4  finished, but the change guard found changes to review or failed
  5  time limit reached
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

PRIMARY_MODEL = "alibaba-token-plan-cn/deepseek-v4.1-flash-1214#max"
FALLBACK_MODEL = "alibaba-cn/deepseek-v4.1-flash-1214#max"
DEFAULT_TIMEOUT_MIN = 30
RULES = {"default": "deny.json", "strict": "deny-strict.json"}
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
SKILL_DIR = Path(__file__).resolve().parent.parent

OK, FAILED, USAGE, QUOTA, GATE, TIMEOUT = range(6)

# OpenCode reports a hard quota stop as provider.quota. Some plan-window messages come
# back as a retryable 429 instead, which OpenCode would retry until the time limit.
QUOTA_TEXT = re.compile(r"insufficient_quota|allocated quota exceeded|quota has been exhausted", re.I)
CONCURRENCY_TEXT = re.compile(r"concurrency", re.I)

CONTINUE_PROMPT = (
    "The previous turn stopped because the model provider ran out of quota. "
    "Check what is already done in the working tree, then finish the original task contract. "
    "Do not redo finished work. All launcher rules still apply."
)


def log(msg):
    print(f"[OPENCODE-WORKER] {msg}", flush=True)


def err(msg):
    print(f"[OPENCODE-WORKER] {msg}", file=sys.stderr, flush=True)


def die(msg, code=USAGE):
    err(msg)
    sys.exit(code)


def git(repo, *args, check=True):
    return subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                          check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def git_line(repo, *args):
    return os.fsdecode(git(repo, *args, check=False)).strip()


# --------------------------------------------------------------------------- workspace

def workspace_root(start):
    """Top-level checkout; ascends out of submodules so .scratch/ never lands inside one."""
    top = git_line(start, "rev-parse", "--show-toplevel")
    if not top:
        die(f"Not a Git repository: {start}. The post-run checks need Git; initialize a repository first.")
    while True:
        parent = git_line(top, "rev-parse", "--show-superproject-working-tree")
        if not parent:
            return Path(top).resolve()
        top = parent


def ignore_scratch(root):
    if subprocess.run(["git", "-C", str(root), "check-ignore", "-q", ".scratch/"]).returncode == 0:
        return
    path = Path(git_line(root, "rev-parse", "--git-path", "info/exclude"))
    if not path.is_absolute():
        path = root / path
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n# dispatch-opencode scratch artifacts\n.scratch/\n")


def find_worktree(root, name):
    out = git(root, "worktree", "list", "--porcelain", "-z", check=False)
    for raw in out.split(b"\0"):
        line = os.fsdecode(raw)
        if line.startswith("worktree ") and Path(line[9:]).name == name:
            return Path(line[9:])
    return None


def created_worktree(stderr_path):
    """OpenCode prints the path it created, which can differ from the requested name."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", stderr_path.read_text(encoding="utf-8", errors="replace"))
    match = re.search(r"^worktree (/.+)$", text, re.M)
    return Path(match[1].strip()) if match and Path(match[1].strip()).is_dir() else None


def worker_guard(*args, capture=False):
    script = Path(__file__).resolve().with_name("worker_guard.py")
    return subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                          stdout=subprocess.PIPE if capture else None, text=True, start_new_session=True)


# --------------------------------------------------------------------------- OpenCode

class Attempt:
    """One `opencode2 run`, with its JSON events parsed as they arrive."""

    def __init__(self):
        self.session = None
        self.error = None
        self.denied = []
        self.quota = False
        self.timed_out = False
        self.rc = None
        self.retries = 0
        self._texts = {}
        self._last_message = None

    @property
    def summary(self):
        return "\n\n".join(self._texts.get(self._last_message, [])).strip()

    def feed(self, line):
        """Parse one event; returns True when the run should stop because quota is gone."""
        try:
            event = json.loads(line)
        except ValueError:
            return False
        if not isinstance(event, dict):
            return False
        self.session = event.get("sessionID") or self.session
        kind, part = event.get("type"), event.get("part") or {}
        if kind == "text":
            self._last_message = part.get("messageID")
            self._texts.setdefault(self._last_message, []).append(part.get("text") or "")
        elif kind == "tool_use":
            state = part.get("state") or {}
            if state.get("status") == "error" and "permission denied" in str(state.get("error")).lower():
                args = state.get("input") or {}
                target = args.get("command") or args.get("path") or json.dumps(args, ensure_ascii=False)
                self.denied.append(f"{part.get('tool')}: {target}"[:200])
        elif kind in ("error", "retry"):
            error = event.get("error") or {}
            text = json.dumps(error, ensure_ascii=False)
            quota = error.get("type") == "provider.quota" or (
                bool(QUOTA_TEXT.search(text)) and not CONCURRENCY_TEXT.search(text))
            if kind == "error":
                self.error = f"{error.get('type')}: {error.get('message')}"
                self.quota = quota
            else:
                self.retries += 1
                if quota:
                    self.error = f"{error.get('type')}: {error.get('message')}"
                    self.quota = True
                    return True
        return False


def stop(proc):
    for sig, wait in ((signal.SIGTERM, 8), (signal.SIGKILL, 5)):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(wait)
            return
        except subprocess.TimeoutExpired:
            pass


def run_once(cmd, prompt, cwd, env, events_path, stderr_path, deadline):
    attempt = Attempt()
    with open(events_path, "ab") as events, open(stderr_path, "ab") as errors:
        # Own process group, so a time limit also ends the private server and shell children.
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=errors, start_new_session=True)

        def expire():
            attempt.timed_out = True
            stop(proc)

        timer = threading.Timer(max(0.1, deadline - time.monotonic()), expire)
        timer.start()
        try:
            try:
                proc.stdin.write(prompt.encode("utf-8"))
                proc.stdin.close()
            except BrokenPipeError:
                pass
            for line in proc.stdout:
                events.write(line)
                events.flush()
                if attempt.feed(line):
                    stop(proc)
                    break
            attempt.rc = proc.wait()
        finally:
            timer.cancel()
            if attempt.rc is None:
                stop(proc)
    return attempt


def launcher_rules(artifacts_rel, guard_run):
    lines = [
        "## Launcher Rules (override anything above that conflicts)",
        "- You are the worker. Do the task yourself in this directory; do not dispatch it to another agent or agent CLI.",
        "- When a command or edit is rejected with \"Permission denied\", do not look for another way to do it. Skip it and report it.",
        f"- Save logs, scripts, drafts, and other evidence under `{artifacts_rel}/`, not under /tmp.",
        "- End with the final summary the contract asks for. It is saved as the task summary, so make it complete on its own.",
    ]
    return "\n".join(lines) + "\n\n" + (guard_run / "rules.md").read_text(encoding="utf-8").rstrip()


def load_rules(args):
    config = json.loads((SKILL_DIR / "resources" / RULES[args.access]).read_text(encoding="utf-8"))
    if args.allow_doc_edits:
        config["permissions"] = [r for r in config["permissions"]
                                 if not (r["action"] == "edit" and r["effect"] == "deny")]
    return json.dumps(config)


# --------------------------------------------------------------------------- main

def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work-dir", default=os.getcwd(), help="any directory in the target repository (default: cwd)")
    p.add_argument("--feature", default="_adhoc", help="feature folder under .scratch/ (default: _adhoc)")
    p.add_argument("--task-id", required=True, help="task folder under .scratch/<feature>/opencode/")
    p.add_argument("--rework", type=int, metavar="N", help="continue the task's session with rework-<N>.md")
    p.add_argument("--access", choices=sorted(RULES),
                   help="default: shell allowed; strict: no shell, writes only under .scratch/ (a rework keeps the task's mode)")
    p.add_argument("--worktree", action="store_true", help="work in a new Git worktree created from HEAD")
    p.add_argument("--model", help="provider/model#variant chosen by the user; disables the provider fallback")
    p.add_argument("--allow-doc-edits", action="store_true", help="let OpenCode edit .md/.html (only when the user asks)")
    p.add_argument("--timeout-min", type=float, default=DEFAULT_TIMEOUT_MIN, help=f"time limit (default: {DEFAULT_TIMEOUT_MIN})")
    p.add_argument("--dry-run", action="store_true", help="print the command without running it")
    args = p.parse_args()
    for flag, value in (("--feature", args.feature), ("--task-id", args.task_id)):
        if not re.fullmatch(r"[\w][\w.\-]*", value) or ".." in value:
            die(f"Invalid {flag}: {value!r}")
    if args.rework is not None and args.rework < 1:
        die("--rework must be 1 or greater")
    if args.rework and args.worktree:
        die("--rework returns to the task's own worktree; drop --worktree")
    if args.timeout_min <= 0:
        die("--timeout-min must be positive")
    return args


def main():
    args = parse_args()
    if not Path(args.work_dir).is_dir():
        die(f"Work directory does not exist: {args.work_dir}")
    root = workspace_root(args.work_dir)

    task_rel = Path(".scratch") / args.feature / "opencode" / args.task_id
    task_dir = root / task_rel
    prefix = f"rework-{args.rework}-" if args.rework else ""
    contract = task_dir / (f"rework-{args.rework}.md" if args.rework else "task.md")
    summary_path = task_dir / f"{prefix}summary.md"
    events_path = task_dir / f"{prefix}events.jsonl"
    stderr_path = task_dir / f"{prefix}stderr.log"
    run_path = task_dir / "run.json"
    if not contract.is_file() or not contract.read_text(encoding="utf-8").strip():
        die(f"Task contract missing or empty: {contract}")

    binary = shutil.which("opencode2") or shutil.which("opencode2", path=str(Path.home() / ".opencode" / "bin"))
    if not binary:
        die("opencode2 not found in PATH or ~/.opencode/bin.", 127)

    cwd, session, worktree = root, None, None
    if args.rework:
        try:
            previous = json.loads(run_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            die(f"No previous run to continue: {run_path}")
        session = previous.get("session")
        if not session:
            die("The previous run has no session to continue; dispatch a new task instead.")
        if previous.get("worktree"):
            worktree = Path(previous["worktree"])
            if not worktree.is_dir():
                die(f"The task's worktree is gone: {worktree}")
            cwd = worktree
        args.access = args.access or previous.get("access")
        args.model = args.model or previous.get("model_override")
    args.access = args.access or "default"
    if args.allow_doc_edits and args.access == "strict":
        die("--allow-doc-edits cannot be combined with --access strict")

    models = [args.model] if args.model else [PRIMARY_MODEL, FALLBACK_MODEL]
    worktree_name = f"{args.feature}-{args.task_id}"
    if args.worktree and find_worktree(root, worktree_name):
        die(f"Worktree {worktree_name} already exists; use --rework or a new --task-id.")

    def command(model):
        cmd = [binary, "run", "--standalone", "-m", model, "--auto", "--archived", "--format", "json"]
        if session:
            return cmd + ["--session", session]
        cmd += ["--title", f"{args.feature}/{args.task_id}"]
        return cmd + ([f"--worktree={worktree_name}"] if args.worktree else [])

    log(f"Root    : {root}")
    log(f"Task    : {contract}")
    log(f"Model   : {models[0]}" + (" (override=user)" if args.model else f" | on quota exhaustion: {models[1]}"))
    log(f"Access  : {args.access} | DocEdits: {'allowed' if args.allow_doc_edits else 'blocked'} | "
        f"Worktree: {worktree or (worktree_name if args.worktree else 'no')} | Limit: {args.timeout_min:g} min")
    if args.dry_run:
        log("DRY RUN : " + " ".join(command(models[0])))
        return OK

    env = dict(os.environ, OPENCODE_CONFIG_CONTENT=load_rules(args))
    guard_args = ["before", "--root", root, "--contract", contract, "--label", f"opencode/{args.feature}/{args.task_id}"]
    if args.rework:
        guard_args += ["--fallback-contract", task_dir / "task.md"]
    if worktree:
        guard_args += ["--extra-repo", worktree]
    if args.access == "strict":
        guard_args.append("--read-only")
    if args.allow_doc_edits:
        guard_args.append("--allow-docs")
    result = worker_guard(*guard_args, capture=True)
    if result.returncode:
        return USAGE
    guard_run = Path(result.stdout.rstrip("\n"))

    started = time.monotonic()
    deadline = started + args.timeout_min * 60
    denied, attempt, used, stopped = [], Attempt(), models[0], None
    new_worktree = None

    def interrupted(signum, _frame):
        raise SystemExit(128 + signum)

    old_handlers = {sig: signal.signal(sig, interrupted) for sig in SIGNALS}
    try:
        ignore_scratch(root)
        (task_dir / "artifacts").mkdir(parents=True, exist_ok=True)
        for path in (summary_path, events_path, stderr_path):
            path.unlink(missing_ok=True)
        if args.worktree and git(root, "status", "--porcelain", "--untracked-files=no").strip():
            err("Note: uncommitted changes in the main checkout are not visible in the new worktree.")

        prompt = contract.read_text(encoding="utf-8").rstrip() + "\n\n" + launcher_rules(task_rel / "artifacts", guard_run) + "\n"
        for index, used in enumerate(models):
            attempt = run_once(command(used), prompt, cwd, env, events_path, stderr_path, deadline)
            denied += attempt.denied
            session = attempt.session or session
            if args.worktree:
                new_worktree = new_worktree or created_worktree(stderr_path) or find_worktree(root, worktree_name)
                cwd = new_worktree or cwd
            if not attempt.quota or attempt.timed_out or index + 1 == len(models):
                break
            err(f"Quota exhausted on {used}; continuing the same session with {models[index + 1]}.")
            if attempt.session:
                prompt = CONTINUE_PROMPT + "\n\n" + prompt
    except SystemExit as exc:
        stopped = exc.code
    except (OSError, subprocess.SubprocessError) as exc:
        attempt.error = str(exc)
    finally:
        for sig in SIGNALS:
            signal.signal(sig, signal.SIG_IGN)
        try:
            guard_args = ["after", "--run", guard_run]
            if args.worktree:
                new_worktree = new_worktree or find_worktree(root, worktree_name)
                if not new_worktree and stderr_path.exists():
                    new_worktree = created_worktree(stderr_path)
                if new_worktree:
                    guard_args += ["--new-worktree", new_worktree]
            guard_exit = worker_guard(*guard_args).returncode
        except OSError as exc:
            err(f"Could not run the change guard: {exc}")
            guard_exit = USAGE
        finally:
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)
    if guard_exit not in (OK, GATE):
        err(f"Change guard failed (exit {guard_exit}). Run directory: {guard_run}")
    worktree = new_worktree or worktree

    if worktree:
        made = worktree / task_rel / "artifacts"
        if made.is_dir():
            shutil.copytree(made, task_dir / "artifacts", dirs_exist_ok=True)
    if attempt.summary:
        summary_path.write_text(attempt.summary + "\n", encoding="utf-8")

    if stopped is not None:
        code = stopped
    elif attempt.timed_out:
        code = TIMEOUT
    elif attempt.quota:
        code = QUOTA
    elif attempt.rc != 0 or attempt.error:
        code = FAILED
    else:
        code = GATE if guard_exit else OK
    run_path.write_text(json.dumps({
        "session": session, "model": used, "model_override": args.model, "fallback_used": used != models[0], "access": args.access,
        "worktree": str(worktree) if worktree else None, "rework": args.rework, "exit_code": code,
        "seconds": round(time.monotonic() - started, 1), "error": attempt.error, "denied": denied,
        "guard_run": str(guard_run), "guard_exit": guard_exit,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    log("-" * 50)
    log(f"Model used: {used}" + (" (fallback provider)" if used != models[0] else ""))
    log(f"Session   : {session} | {time.monotonic() - started:.0f}s")
    if worktree:
        log(f"Worktree  : {worktree}")
    if summary_path.exists():
        log(f"Summary   : {summary_path}")
    else:
        err("OpenCode produced no final summary.")
    if denied:
        log("Rejected by the permission rules:")
        for item in denied:
            log(f"  - {item}")
    if code == TIMEOUT:
        err(f"Stopped at the {args.timeout_min:g} min limit after {attempt.retries} provider retries."
            + (f" Last error: {attempt.error}" if attempt.error else ""))
    elif code == QUOTA:
        err(f"Quota exhausted ({attempt.error}). The orchestrator agent should take over directly.")
    elif code == FAILED:
        err(f"OpenCode failed (rc={attempt.rc}): {attempt.error or 'see ' + str(stderr_path)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
