#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Configurable Governance & Quota Constants
# ---------------------------------------------------------------------------
QUOTA_HARD_STOP_REM=2            # Hard block dispatch when remaining <= 2% before reset (no bypass)
DEFAULT_MODEL="gpt-6.2-sol"

# ---------------------------------------------------------------------------
# CLI Defaults
# ---------------------------------------------------------------------------
FEATURE="_adhoc"
TASK_ID=""
REWORK=""
WORKSPACE_ROOT=""
TASK_FILE=""
LEGACY_SPEC_FILE=""
SUMMARY_FILE=""
WORK_DIR="$(pwd)"
SANDBOX="danger-full-access"
MODEL="$DEFAULT_MODEL"
REASONING_EFFORT="xhigh"
SPEED_TIER="default"
WORK_MODE="auto"
RESUME_LAST=0
SKIP_GIT_CHECK=0
ALLOW_EXTERNAL_PATHS=0
ALLOW_DOC_EDITS=0
IMAGES=()

usage() {
  cat <<'EOF'
Usage: run-codex.sh [options]

Task & Path Options:
  --work-dir <dir>            Codex execution working directory (default: cwd)
  --workspace-root <dir>      Override top-level workspace root for .scratch/
  --feature <slug>            Feature folder under .scratch/ (default: _adhoc)
  --task-id <id>              Task directory under .scratch/<feature>/codex/<id>/
  --rework <N>                Use rework-<N>.md and rework-<N>-summary.md (N >= 1)
  --task-file <file>          Explicit task contract path
  --spec-file <file>          Compatibility alias for --task-file
  --summary-file <file>       Explicit summary output path
  --allow-external-paths      Bypass entry path guard (not recommended)
  --allow-doc-edits           Let Codex edit .md/.html files (only when the user asks for it)

Execution & Speed Options:
  --sandbox <mode>            read-only | workspace-write | danger-full-access
  --model <slug>              Model slug (default: gpt-6.2-sol; auto maps to gpt-6.2-sol)
  --reasoning-effort <level>  Reasoning effort (default: xhigh)
  --speed-tier <tier>         default | fast | ultrafast | auto (default: default; auto maps to default)
  --work-mode <mode>          Compatibility flag (ignored; default-only speed policy)
  --resume-last               Resume latest Codex session in --work-dir
  --skip-git-check            Pass --skip-git-repo-check to codex exec
  --image <file>              Attach image file (repeatable)
  -h, --help                  Show this help
EOF
}

require_arg() {
  if [[ $# -lt 2 ]]; then
    echo "[CODEX-WORKER] Option $1 requires a value." >&2
    exit 2
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --feature)              require_arg "$@"; FEATURE="$2"; shift 2 ;;
    --task-id)              require_arg "$@"; TASK_ID="$2"; shift 2 ;;
    --rework)               require_arg "$@"; REWORK="$2"; shift 2 ;;
    --workspace-root)       require_arg "$@"; WORKSPACE_ROOT="$2"; shift 2 ;;
    --task-file)            require_arg "$@"; TASK_FILE="$2"; shift 2 ;;
    --spec-file)            require_arg "$@"; LEGACY_SPEC_FILE="$2"; shift 2 ;;
    --summary-file)         require_arg "$@"; SUMMARY_FILE="$2"; shift 2 ;;
    --work-dir)             require_arg "$@"; WORK_DIR="$2"; shift 2 ;;
    --sandbox)              require_arg "$@"; SANDBOX="$2"; shift 2 ;;
    --model)                require_arg "$@"; MODEL="$2"; shift 2 ;;
    --reasoning-effort)     require_arg "$@"; REASONING_EFFORT="$2"; shift 2 ;;
    --speed-tier)           require_arg "$@"; SPEED_TIER="$2"; shift 2 ;;
    --work-mode)            require_arg "$@"; WORK_MODE="$2"; shift 2 ;;
    --resume-last)          RESUME_LAST=1; shift ;;
    --skip-git-check)       SKIP_GIT_CHECK=1; shift ;;
    --allow-external-paths) ALLOW_EXTERNAL_PATHS=1; shift ;;
    --allow-doc-edits)      ALLOW_DOC_EDITS=1; shift ;;
    --image)                require_arg "$@"; IMAGES+=("$2"); shift 2 ;;
    -h|--help)              usage; exit 0 ;;
    *)
      echo "[CODEX-WORKER] Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

# Validate slug inputs and enum options
if [[ -z "$FEATURE" || "$FEATURE" == *"/"* || "$FEATURE" == *"\\"* || "$FEATURE" == *".."* ]]; then
  echo "[CODEX-WORKER] Invalid --feature slug: '$FEATURE'" >&2
  exit 2
fi
if [[ -n "$TASK_ID" && ( "$TASK_ID" == *"/"* || "$TASK_ID" == *"\\"* || "$TASK_ID" == *".."* ) ]]; then
  echo "[CODEX-WORKER] Invalid --task-id: '$TASK_ID'" >&2
  exit 2
fi
if [[ -n "$REWORK" ]]; then
  if [[ -z "$TASK_ID" ]]; then
    echo "[CODEX-WORKER] --rework requires --task-id." >&2
    exit 2
  fi
  if ! [[ "$REWORK" =~ ^[1-9][0-9]*$ ]]; then
    echo "[CODEX-WORKER] --rework must be an integer >= 1, got: '$REWORK'" >&2
    exit 2
  fi
fi
case "$SPEED_TIER" in
  auto|default|fast|ultrafast) ;;
  *)
    echo "[CODEX-WORKER] Invalid --speed-tier '$SPEED_TIER'. Expected: auto|default|fast|ultrafast" >&2
    exit 2
    ;;
esac
case "$WORK_MODE" in
  auto|workday|offpeak) ;;
  *)
    echo "[CODEX-WORKER] Invalid --work-mode '$WORK_MODE'. Expected: auto|workday|offpeak" >&2
    exit 2
    ;;
esac

if [[ -n "$TASK_FILE" && -n "$LEGACY_SPEC_FILE" && "$TASK_FILE" != "$LEGACY_SPEC_FILE" ]]; then
  echo "[CODEX-WORKER] Conflicting --task-file and --spec-file values." >&2
  exit 2
fi
if [[ -z "$TASK_FILE" ]]; then
  TASK_FILE="$LEGACY_SPEC_FILE"
fi

if [[ ! -d "$WORK_DIR" ]]; then
  echo "[CODEX-WORKER] Work directory does not exist: $WORK_DIR" >&2
  exit 2
fi
WORK_DIR="$(cd "$WORK_DIR" && pwd -P)"

PYTHON_BIN=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python)"
fi

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[CODEX-WORKER] python3 (or python) is required for canonical path checks and quota parsing." >&2
  exit 2
fi

# Resolve top-level WORKSPACE_ROOT by ascending Git superprojects
resolve_workspace_root() {
  local cur="$1"
  local top=""
  local super=""
  if git -C "$cur" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    top="$(git -C "$cur" rev-parse --show-toplevel 2>/dev/null || true)"
    if [[ -n "$top" && -d "$top" ]]; then
      cur="$(cd "$top" && pwd -P)"
    fi
    while true; do
      super="$(git -C "$cur" rev-parse --show-superproject-working-tree 2>/dev/null || true)"
      if [[ -z "$super" || ! -d "$super" ]]; then
        break
      fi
      cur="$(cd "$super" && pwd -P)"
    done
  fi
  printf '%s\n' "$cur"
}

if [[ -n "$WORKSPACE_ROOT" ]]; then
  if [[ ! -d "$WORKSPACE_ROOT" ]]; then
    echo "[CODEX-WORKER] --workspace-root directory does not exist: $WORKSPACE_ROOT" >&2
    exit 2
  fi
  WORKSPACE_ROOT="$(cd "$WORKSPACE_ROOT" && pwd -P)"
else
  WORKSPACE_ROOT="$(resolve_workspace_root "$WORK_DIR")"
fi

REPO_NAME="$(basename "$WORKSPACE_ROOT")"

# Assemble paths from --task-id when provided
if [[ -n "$TASK_ID" ]]; then
  TASK_DIR="$WORKSPACE_ROOT/.scratch/$FEATURE/codex/$TASK_ID"
  if [[ -z "$TASK_FILE" ]]; then
    if [[ -n "$REWORK" ]]; then
      TASK_FILE="$TASK_DIR/rework-${REWORK}.md"
    else
      TASK_FILE="$TASK_DIR/task.md"
    fi
  fi
  if [[ -z "$SUMMARY_FILE" ]]; then
    if [[ -n "$REWORK" ]]; then
      SUMMARY_FILE="$TASK_DIR/rework-${REWORK}-summary.md"
    else
      SUMMARY_FILE="$TASK_DIR/summary.md"
    fi
  fi
  ARTIFACTS_DIR="$TASK_DIR/artifacts"
  BUILD_DIR="/tmp/${REPO_NAME}-build/${FEATURE}/${TASK_ID}"
else
  if [[ -z "$TASK_FILE" || -z "$SUMMARY_FILE" ]]; then
    echo "[CODEX-WORKER] Provide --task-id, or both --task-file (or --spec-file) and --summary-file." >&2
    exit 2
  fi
  TASK_DIR="$(dirname "$TASK_FILE")"
  ARTIFACTS_DIR="$TASK_DIR/artifacts"
  BUILD_DIR="/tmp/${REPO_NAME}-build/${FEATURE}/$(basename "$TASK_DIR")"
fi

# Collect canonical submodule paths under WORKSPACE_ROOT
SUBMODULES_LIST=""
if [[ -f "$WORKSPACE_ROOT/.gitmodules" ]]; then
  SUBMODULES_LIST="$(git -C "$WORKSPACE_ROOT" config -f "$WORKSPACE_ROOT/.gitmodules" --get-regexp '^submodule\..*\.path$' 2>/dev/null | awk '{print $2}' || true)"
fi
if git -C "$WORKSPACE_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  SUBMODULES_STATUS="$(git -C "$WORKSPACE_ROOT" submodule status --recursive 2>/dev/null | awk '{print $2}' || true)"
  if [[ -n "$SUBMODULES_STATUS" ]]; then
    SUBMODULES_LIST="${SUBMODULES_LIST}"$'\n'"${SUBMODULES_STATUS}"
  fi
fi

# Entry path guard (hard block before creating directories or running codex)
RESOLVED_PATHS="$("$PYTHON_BIN" - "$WORKSPACE_ROOT" "$TASK_FILE" "$SUMMARY_FILE" "$ARTIFACTS_DIR" "$TASK_DIR" "$ALLOW_EXTERNAL_PATHS" "$SUBMODULES_LIST" <<'PY'
import os
import sys

ws_root = os.path.realpath(sys.argv[1])
task_in = sys.argv[2]
summary_in = sys.argv[3]
artifacts_in = sys.argv[4]
task_dir_in = sys.argv[5]
allow_ext = sys.argv[6] == "1"
submodules_raw = sys.argv[7]

def abs_canon(p):
    if not os.path.isabs(p):
        p = os.path.abspath(p)
    return os.path.realpath(p)

task_abs = abs_canon(task_in)
summary_abs = abs_canon(summary_in)
artifacts_abs = abs_canon(artifacts_in)
task_dir_abs = abs_canon(task_dir_in)
scratch_root = os.path.join(ws_root, ".scratch")

# Infer feature & task_id if path matches <ws_root>/.scratch/<feature>/codex/<task-id>/...
inferred_feature = ""
inferred_task_id = ""
try:
    rel = os.path.relpath(task_abs, scratch_root)
    parts = rel.split(os.sep)
    if not rel.startswith("..") and len(parts) >= 4 and parts[1] == "codex":
        inferred_feature = parts[0]
        inferred_task_id = parts[2]
except Exception:
    pass

if inferred_feature and inferred_task_id:
    task_dir_abs = os.path.join(scratch_root, inferred_feature, "codex", inferred_task_id)
    artifacts_abs = os.path.join(task_dir_abs, "artifacts")

submodule_roots = set()
for line in submodules_raw.splitlines():
    s = line.strip()
    if s:
        submodule_roots.add(os.path.realpath(os.path.join(ws_root, s)))

def is_under(child, parent):
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False

def check_path(label, p):
    # 1. Forbidden .codex-tasks segment anywhere
    parts = p.split(os.sep)
    if ".codex-tasks" in parts:
        return f"Forbidden '.codex-tasks' path for {label}: {p}"
    # 2. Forbidden /tmp or /private/tmp
    if is_under(p, "/tmp") or is_under(p, "/private/tmp"):
        return f"Forbidden /tmp path for {label}: {p}"
    # 3. Forbidden inside any Git submodule of WORKSPACE_ROOT
    for sm in sorted(submodule_roots):
        if is_under(p, sm):
            return f"Forbidden submodule path for {label} (inside '{sm}'): {p}. Store task files under '{scratch_root}'."
    # Walk components strictly below ws_root to catch nested git repos / unconfigured submodules
    if is_under(p, ws_root) and p != ws_root:
        rel_parts = os.path.relpath(p, ws_root).split(os.sep)
        cur = ws_root
        for seg in rel_parts[:-1]:
            cur = os.path.join(cur, seg)
            if os.path.exists(os.path.join(cur, ".git")):
                return f"Forbidden nested Git repository path for {label} (inside '{cur}'): {p}"
    # 4. Must reside strictly inside <WORKSPACE_ROOT>/.scratch/
    if not (is_under(p, scratch_root) and p != scratch_root):
        return f"Path for {label} must reside inside '{scratch_root}/': {p}"
    return ""

if not allow_ext:
    for lbl, path_val in (("--task-file", task_abs), ("--summary-file", summary_abs)):
        err = check_path(lbl, path_val)
        if err:
            sys.stderr.write(f"[CODEX-WORKER] Entry path guard blocked launch: {err}\n")
            sys.stderr.write("[CODEX-WORKER] Pass --allow-external-paths only when intentionally overriding governance rules.\n")
            sys.exit(2)

print(task_abs)
print(summary_abs)
print(artifacts_abs)
print(task_dir_abs)
print(inferred_feature)
print(inferred_task_id)
PY
)"

TASK_FILE="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '1p')"
SUMMARY_FILE="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '2p')"
ARTIFACTS_DIR="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '3p')"
TASK_DIR="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '4p')"
INFERRED_FEATURE="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '5p')"
INFERRED_TASK_ID="$(printf '%s\n' "$RESOLVED_PATHS" | sed -n '6p')"

if [[ -z "$TASK_ID" && -n "$INFERRED_FEATURE" && -n "$INFERRED_TASK_ID" ]]; then
  FEATURE="$INFERRED_FEATURE"
  TASK_ID="$INFERRED_TASK_ID"
  BUILD_DIR="/tmp/${REPO_NAME}-build/${FEATURE}/${TASK_ID}"
fi

# Locate Codex binary (unless dry-run)
if command -v codex >/dev/null 2>&1; then
  CODEX_BIN="$(command -v codex)"
elif [[ -x "$HOME/.codex/packages/standalone/current/bin/codex" ]]; then
  CODEX_BIN="$HOME/.codex/packages/standalone/current/bin/codex"
elif [[ "${CODEX_DRY_RUN:-0}" == "1" ]]; then
  CODEX_BIN="(dry-run)"
else
  echo "[CODEX-WORKER] Could not locate codex executable in PATH." >&2
  exit 127
fi

if [[ ! -s "$TASK_FILE" ]]; then
  echo "[CODEX-WORKER] Task file missing or empty: $TASK_FILE" >&2
  exit 2
fi

# Auto-register .scratch/ in host repo info/exclude when not already ignored
if git -C "$WORKSPACE_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if ! git -C "$WORKSPACE_ROOT" check-ignore -q ".scratch/" >/dev/null 2>&1; then
    EXCLUDE_PATH="$(git -C "$WORKSPACE_ROOT" rev-parse --git-path info/exclude 2>/dev/null || true)"
    if [[ -n "$EXCLUDE_PATH" ]]; then
      if [[ "$EXCLUDE_PATH" != /* ]]; then
        EXCLUDE_PATH="$WORKSPACE_ROOT/$EXCLUDE_PATH"
      fi
      mkdir -p "$(dirname "$EXCLUDE_PATH")"
      if [[ ! -f "$EXCLUDE_PATH" ]] || ! grep -qxF ".scratch/" "$EXCLUDE_PATH"; then
        printf "\n# dispatch-codex-worker scratch artifacts\n.scratch/\n" >> "$EXCLUDE_PATH"
      fi
    fi
  fi
fi

# Resolve quota hard floor (<= 2%, no bypass), default model policy, and speed policy
set +e
POLICY_OUTPUT="$("$PYTHON_BIN" - "$SPEED_TIER" "$MODEL" "$DEFAULT_MODEL" "$QUOTA_HARD_STOP_REM" <<'PY'
import datetime
import glob
import json
import os
import sys

speed_tier, model_arg, default_model, hard_stop_rem_s = sys.argv[1:5]
HARD_STOP_REM = float(hard_stop_rem_s)

now_env = os.environ.get("CODEX_NOW_EPOCH", "").strip()
now_epoch = float(now_env) if now_env else datetime.datetime.now().timestamp()

def parse_iso_ts(raw):
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return None

sessions_dir = os.environ.get("CODEX_SESSIONS_DIR", "").strip() or os.path.expanduser("~/.codex/sessions")
latest_rl = None
latest_ts = -1.0
latest_mtime = -1.0

if os.path.isdir(sessions_dir):
    pattern = os.path.join(sessions_dir, "**", "rollout-*.jsonl")
    files = glob.glob(pattern, recursive=True)
    files_with_mtime = []
    for fp in files:
        try:
            files_with_mtime.append((os.path.getmtime(fp), fp))
        except OSError:
            pass
    files_with_mtime.sort(key=lambda x: x[0], reverse=True)
    for mtime, fp in files_with_mtime[:40]:
        file_rl = None
        file_ts = None
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    if "rate_limits" not in line or "token_count" not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if obj.get("type") != "event_msg":
                        continue
                    payload = obj.get("payload") or {}
                    if payload.get("type") != "token_count":
                        continue
                    rl = payload.get("rate_limits")
                    if isinstance(rl, dict) and isinstance(rl.get("primary"), dict):
                        ts = parse_iso_ts(obj.get("timestamp"))
                        if ts is None:
                            ts = mtime
                        file_rl = rl
                        file_ts = ts
        except OSError:
            continue
        if file_rl is not None and file_ts is not None:
            if (file_ts, mtime) > (latest_ts, latest_mtime):
                latest_ts = file_ts
                latest_mtime = mtime
                latest_rl = file_rl

# Hard quota floor check (applies to ALL --speed-tier and --model values, no bypass,
# remains enforced even if snapshot is >6h old as long as now < resets_at).
if latest_rl is not None:
    for win_name in ("primary", "secondary"):
        win = latest_rl.get(win_name)
        if not isinstance(win, dict):
            continue
        try:
            used = float(win["used_percent"])
            win_min = float(win["window_minutes"])
            resets_at = float(win["resets_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if win_min <= 0 or now_epoch >= resets_at:
            continue
        rem = max(0.0, min(100.0, 100.0 - used))
        if rem <= HARD_STOP_REM:
            reset_local = datetime.datetime.fromtimestamp(resets_at).astimezone().strftime("%Y-%m-%d %H:%M")
            left_h = (resets_at - now_epoch) / 3600.0
            left_str = f"{left_h / 24.0:.1f}d" if left_h >= 24.0 else f"{left_h:.1f}h"
            sys.stderr.write(
                f"[CODEX-WORKER] Quota hard stop: {win_name} remaining quota is {rem:.1f}% "
                f"(<= {HARD_STOP_REM:.0f}% floor; used={used:.1f}%, resets at {reset_local} local, in {left_str}). "
                f"Dispatch blocked; the orchestrator agent should take over directly.\n"
            )
            sys.exit(3)

# Speed tier policy
if speed_tier == "default":
    res_speed = "default"
    speed_log = "default"
elif speed_tier == "auto":
    res_speed = "default"
    speed_log = "auto -> default (default-only policy)"
else:
    res_speed = speed_tier
    speed_log = f"{speed_tier} (override=user)"

# Model selection policy (fixed default gpt-6.2-sol; auto maps to default; explicit slug overrides)
if model_arg == default_model:
    res_model = default_model
    model_log = default_model
elif model_arg == "auto":
    res_model = default_model
    model_log = f"auto -> {default_model} (fixed-default policy)"
elif model_arg:
    res_model = model_arg
    model_log = f"{model_arg} (override=user)"
else:
    res_model = ""
    model_log = "(codex default)"

print(res_speed)
print(speed_log)
print(res_model)
print(model_log)
PY
)"
POLICY_RC=$?
set -e
if [[ "$POLICY_RC" -ne 0 ]]; then
  exit "$POLICY_RC"
fi

RESOLVED_SPEED_TIER="$(printf '%s\n' "$POLICY_OUTPUT" | sed -n '1p')"
SPEED_LOG="$(printf '%s\n' "$POLICY_OUTPUT" | sed -n '2p')"
RESOLVED_MODEL="$(printf '%s\n' "$POLICY_OUTPUT" | sed -n '3p')"
MODEL_LOG="$(printf '%s\n' "$POLICY_OUTPUT" | sed -n '4p')"

# ---------------------------------------------------------------------------
# Doc edit gate: Codex must not touch .md/.html files. The rule is appended to
# the prompt, and files are compared before/after the run (exit code 4).
# ---------------------------------------------------------------------------
DOC_GATE=1
if [[ "$ALLOW_DOC_EDITS" -eq 1 || "$SANDBOX" == "read-only" ]]; then
  DOC_GATE=0
fi
DOC_RULE="$(cat <<'EOF'
## Launcher Rule: No Markdown or HTML Edits (overrides any conflicting scope above)
- Do NOT create, modify, or delete any `.md` or `.html` file. The launcher compares these files before and after your run and rejects changes.
- Only exception: summaries, reports, and evidence this contract asks for inside Git-ignored process directories such as `.scratch/`.
- If your code changes require `.md` or `.html` updates, list each file and the needed content under "Docs To Update" in your final response; the orchestrator agent makes those edits.
EOF
)"

# Prints "<repo>\t<base commit>" for the workspace, the --work-dir repo, and initialized submodules.
doc_gate_repos() {
  local dir top base
  {
    printf '%s\n' "$WORKSPACE_ROOT" "$WORK_DIR"
    while IFS= read -r dir; do
      if [[ -n "$dir" && -e "$WORKSPACE_ROOT/$dir/.git" ]]; then
        printf '%s\n' "$WORKSPACE_ROOT/$dir"
      fi
    done <<< "$SUBMODULES_LIST"
  } | while IFS= read -r dir; do
    top="$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null || true)"
    [[ -n "$top" ]] || continue
    # Repos without commits are compared against the empty tree
    base="$(git -C "$top" rev-parse --verify -q HEAD || git -C "$top" hash-object -t tree /dev/null)"
    printf '%s\t%s\n' "$top" "$base"
  done | sort -u
}

# Prints "<path>\t<sha256 or absent>" for each .md/.html file differing from the base commit.
doc_gate_snapshot() {
  "$PYTHON_BIN" - "$WORKSPACE_ROOT/.scratch" "$DOC_REPOS" <<'PY'
import hashlib
import os
import subprocess
import sys

scratch = os.path.realpath(sys.argv[1]) + os.sep
SPEC = ["--", ":(icase)*.md", ":(icase)*.html"]

def git(repo, *args):
    out = subprocess.run(["git", "--no-optional-locks", "-C", repo, *args, *SPEC],
                         check=True, stdout=subprocess.PIPE).stdout
    return [os.fsdecode(p) for p in out.split(b"\0") if p]

rows = set()
for line in sys.argv[2].splitlines():
    repo, base = line.rsplit("\t", 1)
    names = git(repo, "diff", "--name-only", "--no-renames", "--no-ext-diff", "-z", base)
    names += git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    for name in names:
        path = os.path.join(os.path.realpath(repo), name)
        if path.startswith(scratch):
            continue
        state = "absent"
        if os.path.islink(path):
            state = "link:" + os.readlink(path)
        elif os.path.isfile(path):
            with open(path, "rb") as f:
                state = hashlib.sha256(f.read()).hexdigest()
        rows.add(path + "\t" + state)
sys.stdout.buffer.write(os.fsencode("".join(r + "\n" for r in sorted(rows))))
PY
}

# Create task output directories after guard and quota checks pass
mkdir -p "$(dirname "$SUMMARY_FILE")" "$ARTIFACTS_DIR"
rm -f "$SUMMARY_FILE"

# Build codex exec arguments
ARGS=("exec" "--cd" "$WORK_DIR" "--sandbox" "$SANDBOX" "--color" "never")
if [[ "$RESUME_LAST" -eq 1 ]]; then
  ARGS+=("resume" "--last")
fi
if [[ "$SKIP_GIT_CHECK" -eq 1 ]]; then
  ARGS+=("--skip-git-repo-check")
fi
if [[ -n "$RESOLVED_MODEL" ]]; then
  ARGS+=("--model" "$RESOLVED_MODEL")
fi
if [[ -n "$REASONING_EFFORT" ]]; then
  ARGS+=("-c" "model_reasoning_effort=\"$REASONING_EFFORT\"")
fi
if [[ -n "$RESOLVED_SPEED_TIER" ]]; then
  ARGS+=("-c" "service_tier=\"$RESOLVED_SPEED_TIER\"")
fi
if [[ ${#IMAGES[@]} -gt 0 ]]; then
  for img in "${IMAGES[@]}"; do
    ARGS+=("--image" "$img")
  done
fi
ARGS+=("--output-last-message" "$SUMMARY_FILE" "-")

echo "[CODEX-WORKER] Binary  : $CODEX_BIN"
echo "[CODEX-WORKER] RootDir : $WORKSPACE_ROOT"
echo "[CODEX-WORKER] WorkDir : $WORK_DIR"
echo "[CODEX-WORKER] Sandbox : $SANDBOX | ResumeLast: $RESUME_LAST | Effort: ${REASONING_EFFORT:-(default)}"
echo "[CODEX-WORKER] Model   : $MODEL_LOG"
echo "[CODEX-WORKER] Speed   : $SPEED_LOG"
echo "[CODEX-WORKER] Task    : $TASK_FILE"
echo "[CODEX-WORKER] Summary : $SUMMARY_FILE"
echo "[CODEX-WORKER] Artifact: $ARTIFACTS_DIR"
echo "[CODEX-WORKER] BuildDir: $BUILD_DIR"
if [[ "$ALLOW_EXTERNAL_PATHS" -eq 1 ]]; then
  echo "[CODEX-WORKER] Guard   : bypassed (--allow-external-paths)"
fi
if [[ "$DOC_GATE" -eq 1 ]]; then
  echo "[CODEX-WORKER] DocGate : on (.md/.html edits rejected with exit code 4)"
elif [[ "$ALLOW_DOC_EDITS" -eq 1 ]]; then
  echo "[CODEX-WORKER] DocGate : bypassed (--allow-doc-edits)"
else
  echo "[CODEX-WORKER] DocGate : off (read-only sandbox)"
fi
echo "------------------------------------------------------------"

export CODEX_WORKSPACE_ROOT="$WORKSPACE_ROOT"
export CODEX_TASK_DIR="$TASK_DIR"
export CODEX_ARTIFACTS_DIR="$ARTIFACTS_DIR"
export CODEX_BUILD_DIR="$BUILD_DIR"

if [[ "${CODEX_DRY_RUN:-0}" == "1" ]]; then
  echo "[CODEX-WORKER] DRY RUN : $CODEX_BIN ${ARGS[*]}"
  exit 0
fi

DOC_REPOS=""
DOC_BEFORE=""
if [[ "$DOC_GATE" -eq 1 ]]; then
  DOC_REPOS="$(doc_gate_repos)"
  if [[ -n "$DOC_REPOS" ]]; then
    DOC_BEFORE="$(doc_gate_snapshot)"
  else
    echo "[CODEX-WORKER] WARNING: Not a Git repository; .md/.html changes cannot be checked after the run." >&2
  fi
fi

set +e
(
  cd "$WORK_DIR" || exit 1
  if [[ "$DOC_GATE" -eq 1 ]]; then
    "$CODEX_BIN" "${ARGS[@]}" < <(cat "$TASK_FILE"; printf '\n\n%s\n' "$DOC_RULE")
  else
    "$CODEX_BIN" "${ARGS[@]}" < "$TASK_FILE"
  fi
)
CODEX_RC=$?
set -e

echo "------------------------------------------------------------"
DOC_CHANGED=""
if [[ -n "$DOC_REPOS" ]]; then
  DOC_AFTER="$(doc_gate_snapshot)"
  DOC_CHANGED="$(LC_ALL=C comm -3 <(printf '%s\n' "$DOC_BEFORE" | LC_ALL=C sort) <(printf '%s\n' "$DOC_AFTER" | LC_ALL=C sort) \
    | awk -F'\t' '{ p = ($1 == "" ? $2 : $1); if (p != "") print p }' | LC_ALL=C sort -u)"
  if [[ -n "$DOC_CHANGED" ]]; then
    echo "[CODEX-WORKER] Doc edit gate: .md/.html files changed during this run:" >&2
    printf '%s\n' "$DOC_CHANGED" | sed 's/^/  - /' >&2
    echo "[CODEX-WORKER] The orchestrator agent must review these files; edits made by the user meanwhile are listed too." >&2
  fi
fi
if [[ "$CODEX_RC" -ne 0 ]]; then
  echo "[CODEX-WORKER] Codex exited with non-zero code: $CODEX_RC" >&2
  exit "$CODEX_RC"
fi
if [[ ! -f "$SUMMARY_FILE" ]]; then
  echo "[CODEX-WORKER] Warning: Codex exited 0, but summary file was not created at: $SUMMARY_FILE" >&2
else
  echo "[CODEX-WORKER] Codex run finished. Final summary saved to: $SUMMARY_FILE"
  TMP_REFS="$(grep -nE '(/tmp/|/private/tmp/)' "$SUMMARY_FILE" | head -n 5 || true)"
  if [[ -n "$TMP_REFS" ]]; then
    echo "[CODEX-WORKER] WARNING: Summary references /tmp/ paths! Verify all retained evidence is saved in '$ARTIFACTS_DIR' and update links:" >&2
    printf '%s\n' "$TMP_REFS" >&2
  fi
fi
if [[ -n "$DOC_CHANGED" ]]; then
  exit 4
fi
