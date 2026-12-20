#!/usr/bin/env python3
"""skillctl：跨 Agent、跨机器管理从 GitHub 拉取的 skill。

清单是工作 clone 根目录的 skills.json，记录装哪些 skill、叫什么名字，
以及每个上游仓库用哪个提交（两台机器因此装同一版本）。
skill 实体装在 ~/.agents/skills/<安装名>/（Codex 读取），
~/.claude/skills/<安装名> 是指向它的软链接（Claude Code 读取）；装了 Antigravity（有 ~/.gemini）的机器
上，~/.gemini/config/skills/<安装名> 也是指向它的软链接。
上游仓库浅 clone 在 ~/.local/share/agent-skills/repos/<owner>/<repo>/。

只依赖 git 和 Python 3.9 标准库。README 有漂移时，设置了 SKILLCTL_UPDATE_README 的机器
用 opencode 按 .opencode/agents/sync-readme.md 改 README，其余机器只提醒。
设计原则见仓库 README「设计原则」一节，改动行为前先对照。

环境变量：
  SKILLCTL_UPDATE_README  设为 1 时，清单变化后自动调用 opencode 改 README；只在主力机设置

测试用：
  SKILLCTL_GIT_BASE   上游仓库地址前缀，默认 https://github.com/
  SKILLCTL_FORCE_TTY  设为 1 时把标准输入当作终端，走交互流程
  SKILLCTL_OPENCODE   opencode 可执行文件路径，设为空表示没有 opencode
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSION = 1
MARKER = ".skillctl.json"
# 复制和计算哈希时都跳过；node_modules 体积大且和本机环境绑定
IGNORED = {".git", ".DS_Store", "node_modules"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

# 静态保留名。Codex 自带的 skill 名在运行时从 ~/.codex/skills/.system/ 读取。
RESERVED_GENERIC = {
    "review", "qa", "ship", "spec", "learn", "health",
    "tdd", "research", "triage", "teach", "code-review", "retro",
}
RESERVED_CLAUDE_SKILLS = {
    "batch", "claude-api", "dataviz", "debug", "design", "design-sync",
    "doctor", "fewer-permission-prompts", "loop", "run", "run-skill-generator",
    "simplify", "update-config", "verify", "workflow-authoring",
    "checkup", "proactive",
}
RESERVED_CLAUDE_COMMANDS = {"init", "schedule", "security-review"}

SCRIPT = Path(__file__).resolve()
WORK = SCRIPT.parent.parent
MANIFEST = WORK / "skills.json"

HOME = Path.home()
DATA = HOME / ".local" / "share" / "agent-skills"
REPOS = DATA / "repos"
AGENTS_DIR = HOME / ".agents" / "skills"
CLAUDE_DIR = HOME / ".claude" / "skills"
GEMINI_DIR = HOME / ".gemini" / "config" / "skills"
CODEX_DIR = HOME / ".codex" / "skills"
CODEX_SYSTEM = CODEX_DIR / ".system"
BIN_LINK = HOME / ".local" / "bin" / "skillctl"
EMPTY_GIT = DATA / "empty.git"
README_AGENT = "sync-readme"
README_AGENT_FILE = WORK / ".opencode" / "agents" / f"{README_AGENT}.md"
SYNC_RULES = WORK / "scripts" / "sync-rules.py"
OPENCODE_TIMEOUT = 300

GIT_BASE = os.environ.get("SKILLCTL_GIT_BASE", "https://github.com/")
GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")
# 网络卡住时尽快失败：SSH 连接和保活各给 15 秒；HTTPS 传输连续 30 秒低于 1KB/s 就放弃。
# 不设总时长上限，慢但仍在传的大仓库照样能 clone 完。
GIT_ENV.setdefault("GIT_SSH_COMMAND",
                   "ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=2")
GIT_OPTS = ["-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=30"]
LS_REMOTE_TIMEOUT = 30
NET_WORKERS = 16


class SkillctlError(Exception):
    pass


# ---------- 通用 ----------

def say(msg=""):
    print(msg, flush=True)


def warn(msg):
    print(msg, file=sys.stderr, flush=True)


TZ = datetime.timezone(datetime.timedelta(hours=8))
EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def now():
    """当前时间，固定用 UTC+8，精确到秒。"""
    return datetime.datetime.now(TZ).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def stamp_of(entry):
    """把 updated_at 解析成带时区的时间，用于比较先后；无法解析的视为最早。"""
    text = (entry or {}).get("updated_at", "")
    try:
        t = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return EPOCH
    return t if t.tzinfo else t.replace(tzinfo=TZ)


def git(args, cwd=None, check=True, timeout=None):
    try:
        proc = subprocess.run(
            ["git"] + GIT_OPTS + args, cwd=cwd, env=GIT_ENV, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
    except subprocess.TimeoutExpired:
        proc = subprocess.CompletedProcess(args, 124, "", f"timed out after {timeout}s")
    if check and proc.returncode != 0:
        raise SkillctlError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def run_parallel(fn, items):
    """对每个 item 并发执行 fn，返回 {item: (结果, SkillctlError 或 None)}。用于互不相干的网络操作。"""
    items = list(items)
    if not items:
        return {}
    with ThreadPoolExecutor(max_workers=min(NET_WORKERS, len(items))) as pool:
        futures = {item: pool.submit(fn, item) for item in items}
    out = {}
    for item, f in futures.items():
        try:
            out[item] = (f.result(), None)
        except SkillctlError as e:
            out[item] = (None, e)
    return out


def write_atomic(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def is_tty():
    return os.environ.get("SKILLCTL_FORCE_TTY") == "1" or sys.stdin.isatty()


def ask(prompt):
    sys.stdout.write(prompt)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise SkillctlError("input ended, cancelled")
    return line.strip()


# ---------- 清单 ----------

def empty_manifest():
    return {"version": VERSION, "skills": {}, "repos": {}}


def dump_manifest(data):
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def parse_manifest(text, source):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise SkillctlError(f"{source} is not valid JSON: {e}")
    if not isinstance(data, dict) or "version" not in data or not isinstance(data.get("skills"), dict):
        raise SkillctlError(f"{source} is not a skillctl manifest: missing top-level version or skills")
    if not isinstance(data.setdefault("repos", {}), dict):
        raise SkillctlError(f"{source}: repos is not an object")
    return data


def load_manifest(path=MANIFEST):
    if not path.exists():
        return empty_manifest()
    return parse_manifest(path.read_text(encoding="utf-8"), path)


def save_manifest(data, path=MANIFEST):
    write_atomic(path, dump_manifest(data))


def merge_manifests(local, other):
    """skill 条目和仓库版本都逐条合并，取 updated_at 较晚的整条；时间相同保留本机。

    返回合并结果和被另一份覆盖的键列表：skill 标识带冒号，仓库名 owner/repo 不带。
    """
    merged = {"version": VERSION, "skills": dict(local["skills"]), "repos": dict(local.get("repos", {}))}
    changed = []
    for section in ("skills", "repos"):
        for key, entry in other.get(section, {}).items():
            mine = merged[section].get(key)
            if mine is None or stamp_of(entry) > stamp_of(mine):
                if mine != entry:
                    changed.append(key)
                merged[section][key] = entry
    return merged, changed


def split_id(sid):
    repo, _, path = sid.partition(":")
    if not REPO_RE.match(repo) or not path:
        raise SkillctlError(f"invalid skill id: {sid}")
    return repo, path


def present(manifest):
    return {sid: e for sid, e in manifest["skills"].items() if e.get("state") == "present"}


def repos_in_use(manifest):
    return {split_id(sid)[0] for sid in present(manifest)}


def pin_of(manifest, repo):
    return manifest.get("repos", {}).get(repo, {}).get("commit")


def set_pin(manifest, repo, commit, stamp=None):
    manifest.setdefault("repos", {})[repo] = {"commit": commit, "updated_at": stamp or now()}


def describe_change(sid, old, new):
    if ":" not in sid:
        if old and old.get("commit"):
            return f"{sid} version {old['commit'][:7]} -> {new['commit'][:7]}"
        return f"{sid} pinned at {new['commit'][:7]}"
    name = new.get("name")
    if new.get("state") == "removed":
        return f"remove {old.get('name', name) if old else name} ({sid})"
    if not old or old.get("state") != "present":
        return f"add {name} ({sid})"
    if old.get("name") != name:
        return f"rename {old.get('name')} -> {name} ({sid})"
    return f"update {name} ({sid})"


# ---------- 工作 clone ----------

def git_dir():
    out = git(["rev-parse", "--git-dir"], cwd=WORK, check=False)
    if out.returncode != 0:
        return None
    p = Path(out.stdout.strip())
    return p if p.is_absolute() else WORK / p


def pending_path():
    d = git_dir()
    return d / "skillctl-pending.json" if d else None


def recover_pending():
    pending = pending_path()
    if not pending or not pending.exists():
        return
    other = parse_manifest(pending.read_text(encoding="utf-8"), pending)
    merged, _ = merge_manifests(load_manifest(), other)
    save_manifest(merged)
    pending.unlink()
    say("Merged the pending manifest left by an interrupted run")


def upstream_ref():
    out = git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], cwd=WORK, check=False)
    return out.stdout.strip() if out.returncode == 0 else None


def pull_work():
    """拉取工作 clone：合并远端清单与本地未提交修改，再快进。"""
    if git_dir() is None:
        warn(f"Note: {WORK} is not a git repository, skipping pull")
        return
    recover_pending()
    fetch = git(["fetch", "--quiet"], cwd=WORK, check=False)
    if fetch.returncode != 0:
        warn(f"Note: failed to fetch the work clone, using the local manifest ({fetch.stderr.strip()})")
        return
    up = upstream_ref()
    if not up:
        warn("Note: the work clone's current branch has no upstream, skipping pull")
        return
    behind = int(git(["rev-list", "--count", f"HEAD..{up}"], cwd=WORK).stdout.strip() or 0)
    if behind == 0:
        return

    remote_text = git(["show", f"{up}:skills.json"], cwd=WORK, check=False)
    remote = parse_manifest(remote_text.stdout, f"{up}:skills.json") if remote_text.returncode == 0 else empty_manifest()
    merged, _ = merge_manifests(load_manifest(), remote)
    pending = pending_path()
    write_atomic(pending, dump_manifest(merged))

    tracked = git(["cat-file", "-e", "HEAD:skills.json"], cwd=WORK, check=False).returncode == 0
    if tracked:
        git(["checkout", "--", "skills.json"], cwd=WORK)
    elif MANIFEST.exists():
        MANIFEST.unlink()
    ff = git(["merge", "--ff-only", "--quiet", up], cwd=WORK, check=False)
    os.replace(pending, MANIFEST)
    if ff.returncode != 0:
        warn(f"Cannot fast-forward the work clone, left it as is; the remote manifest was merged: {ff.stderr.strip()}")
    else:
        say(f"Fast-forwarded the work clone by {behind} commit(s)")


# ---------- skill 文件 ----------

def read_frontmatter(skill_md):
    """返回 (name, 描述)。多行描述合并成一行。"""
    try:
        return parse_frontmatter(skill_md.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return "", ""


def description_at(d, commit, path):
    """仓库副本里某个提交的 SKILL.md 描述，取不到时返回空字符串。"""
    out = git(["show", f"{commit}:{'' if path == '.' else path + '/'}SKILL.md"], cwd=d, check=False)
    return parse_frontmatter(out.stdout)[1] if out.returncode == 0 else ""


def parse_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return "", ""
    name, desc = "", ""
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            break
        m = re.match(r"^name:\s*(.*)$", line)
        if m and not name:
            name = m.group(1).strip().strip("'\"")
        m = re.match(r"^description:\s*(.*)$", line)
        if m and not desc:
            desc = m.group(1).strip().strip("'\"")
            if desc in ("", ">", "|", ">-", "|-"):
                block = []
                for nxt in lines[i + 1:]:
                    if nxt.strip() and not nxt.startswith((" ", "\t")):
                        break
                    if nxt.strip():
                        block.append(nxt.strip())
                desc = " ".join(block)
    return name, desc


def rewrite_name(skill_md, new_name):
    text = skill_md.read_text(encoding="utf-8")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        lines = ["---", f"name: {new_name}", "---"] + lines
    else:
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            raise SkillctlError(f"{skill_md}: frontmatter has no closing ---")
        for i in range(1, end):
            if re.match(r"^name:", lines[i]):
                lines[i] = f"name: {new_name}"
                break
        else:
            lines.insert(1, f"name: {new_name}")
    skill_md.write_text("\n".join(lines), encoding="utf-8")


def gitignored(directory):
    """skill 自带的 .gitignore 忽略的路径，目录以 / 结尾。

    这些多是 skill 运行时生成的文件（缓存、下载的二进制、更新检查记录），上游自己也不跟踪，
    不算手改。安装目录不是 git 仓库，借一个空的裸仓库让 git 按 .gitignore 规则判断。
    """
    if not EMPTY_GIT.is_dir():
        EMPTY_GIT.parent.mkdir(parents=True, exist_ok=True)
        git(["init", "-q", "--bare", str(EMPTY_GIT)], check=False)
    out = git(["--git-dir", str(EMPTY_GIT), "--work-tree", str(directory), "ls-files", "-z", "--others",
               "--ignored", "--directory", "--exclude-per-directory=.gitignore"], check=False)
    return set(filter(None, out.stdout.split("\0"))) if out.returncode == 0 else set()


def content_hash(directory):
    h = hashlib.sha256()
    files, has_gitignore = [], False
    for root, dirs, names in os.walk(directory):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED)
        for n in names:
            if n in IGNORED or (root == str(directory) and n == MARKER):
                continue
            has_gitignore = has_gitignore or n == ".gitignore"
            files.append(Path(root, n).relative_to(directory).as_posix())
    if has_gitignore:
        skip = gitignored(directory)
        skip_dirs = tuple(s for s in skip if s.endswith("/"))
        files = [rel for rel in files if rel not in skip and not rel.startswith(skip_dirs)]
    for rel in sorted(files):
        f = Path(directory, rel)
        h.update(rel.encode() + b"\0")
        h.update(f.read_bytes() if not f.is_symlink() else os.readlink(f).encode())
        h.update(b"\0")
    return h.hexdigest()


def read_marker(directory):
    f = directory / MARKER
    if directory.is_symlink() or not f.is_file():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def write_marker(directory, sid, commit):
    data = {"id": sid, "commit": commit, "hash": content_hash(directory)}
    (directory / MARKER).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def discover(repo_dir):
    """列出仓库里所有包含 SKILL.md 的目录，返回 [(路径, name, 描述)]。"""
    found = []
    for root, dirs, names in os.walk(repo_dir):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "node_modules"))
        if "SKILL.md" in names:
            rel = Path(root).relative_to(repo_dir).as_posix()
            name, desc = read_frontmatter(Path(root, "SKILL.md"))
            found.append((rel if rel != "" else ".", name, desc))
    return sorted(found, key=lambda x: (x[0] != ".", x[0]))


def points_to(link, target):
    if not link.is_symlink():
        return False
    dest = Path(os.path.normpath(os.path.join(str(link.parent), os.readlink(link))))
    return dest == target


def remove_link_to(link, target):
    if points_to(link, target):
        link.unlink()


# ---------- 仓库副本 ----------

def repo_dir(repo):
    return REPOS / repo


def ensure_repo(repo):
    """仓库副本不存在就浅 clone 默认分支的最新提交。"""
    d = repo_dir(repo)
    if (d / ".git").exists():
        return d
    d.parent.mkdir(parents=True, exist_ok=True)
    say(f"clone {repo} …")
    git(["clone", "--quiet", "--depth", "1", f"{GIT_BASE}{repo}", str(d)])
    return d


def head(d):
    return git(["rev-parse", "HEAD"], cwd=d).stdout.strip()


def has_commit(d, commit):
    return git(["cat-file", "-e", f"{commit}^{{commit}}"], cwd=d, check=False).returncode == 0


def checkout(d, commit):
    """把仓库副本切到指定提交，本地缺这个提交就只拉它一个。"""
    if head(d) == commit:
        return
    if git(["status", "--porcelain", "--untracked-files=no"], cwd=d).stdout.strip():
        raise SkillctlError(f"repo copy {d} has local changes, not switching to {commit[:7]}")
    if not has_commit(d, commit):
        git(["fetch", "--quiet", "--depth", "1", "origin", commit], cwd=d, check=False)
    if not has_commit(d, commit):
        raise SkillctlError(f"cannot fetch commit {commit[:7]}: network down or upstream history rewritten")
    git(["reset", "--hard", "--quiet", commit], cwd=d)


def fetch_latest(d):
    """拉取默认分支的最新提交，返回它的哈希，不切换。"""
    fetch = git(["fetch", "--quiet", "--depth", "1", "origin"], cwd=d, check=False)
    if fetch.returncode != 0:
        raise SkillctlError(f"fetch failed: {fetch.stderr.strip()}")
    return git(["rev-parse", "origin/HEAD"], cwd=d).stdout.strip()


def self_repo(manifest):
    """返回清单里和工作 clone 是同一个仓库的键，没有则返回 None。

    这个仓库既放 skill 也放清单，每次提交清单都会让它出现新提交，
    所以只看 skill 目录有没有变化，不看提交号。
    """
    if git_dir() is None:
        return None
    url = git(["remote", "get-url", "origin"], cwd=WORK, check=False).stdout.strip()
    m = re.search(r"([^/:]+)/([^/]+?)(?:\.git)?/?$", url)
    if not m:
        return None
    key = f"{m.group(1)}/{m.group(2)}".lower()
    return next((r for r in repos_in_use(manifest) if r.lower() == key), None)


def paths_in_use(manifest, repo):
    return sorted({split_id(sid)[1] for sid in present(manifest) if split_id(sid)[0] == repo})


def skills_changed(d, old, new, paths):
    """old 到 new 之间 paths 下有没有文件变化；paths 含整个仓库或无法比较时返回 None。"""
    if paths is None or "." in paths:
        return None
    if not paths:
        return False
    r = git(["diff", "--quiet", old, new, "--"] + list(paths), cwd=d, check=False)
    return {0: False, 1: True}.get(r.returncode)


def skill_paths_at(d, commit):
    """提交里所有含 SKILL.md 的目录，仓库根目录记为 .；读不到提交时返回 None。"""
    out = git(["ls-tree", "-r", "--name-only", commit], cwd=d, check=False)
    if out.returncode != 0:
        return None
    files = out.stdout.splitlines()
    paths = set()
    for f in files:
        if f == "SKILL.md":
            paths.add(".")
        elif f.endswith("/SKILL.md"):
            paths.add(f[: -len("/SKILL.md")])
    return paths


def skill_dirs(d, old, new):
    """返回 (两个提交里所有 skill 目录的并集, 新增的, 删除的)；读不到提交时并集为 None。"""
    old_paths, new_paths = skill_paths_at(d, old), skill_paths_at(d, new)
    if old_paths is None or new_paths is None:
        return None, [], []
    return sorted(old_paths | new_paths), sorted(new_paths - old_paths), sorted(old_paths - new_paths)


def prepare_repo(manifest, repo, report):
    """让仓库副本停在清单记录的提交；清单没记录时记下副本当前的提交。"""
    try:
        d = ensure_repo(repo)
        pin = pin_of(manifest, repo)
        if pin:
            checkout(d, pin)
        else:
            set_pin(manifest, repo, head(d))
        return True
    except SkillctlError as e:
        report.problem(f"{repo}: {e}")
        return False


# ---------- 名字 ----------

def reserved_names():
    names = RESERVED_GENERIC | RESERVED_CLAUDE_SKILLS | RESERVED_CLAUDE_COMMANDS
    if CODEX_SYSTEM.is_dir():
        names |= {p.name for p in CODEX_SYSTEM.iterdir() if (p / "SKILL.md").is_file()}
    return names


def link_dirs():
    """放指向 T 的软链接 L 的目录。Antigravity 的目录只在本机有 ~/.gemini 时才算，免得在没装它的机器上凭空创建。"""
    dirs = [CLAUDE_DIR]
    if GEMINI_DIR.parent.parent.is_dir():
        dirs.append(GEMINI_DIR)
    return dirs


def global_dirs():
    """本机所有项目都能看到的 skill 目录。"""
    return [AGENTS_DIR] + link_dirs() + [CODEX_DIR]


def project_dirs():
    return [Path.cwd() / ".agents" / "skills", Path.cwd() / ".claude" / "skills"]


def scan_dirs():
    out, seen = [], set()
    for d in global_dirs() + [CODEX_SYSTEM] + project_dirs():
        key = os.path.realpath(str(d))
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def taken_by(name, sid, dirs):
    """返回 dirs 里第一个被占着的同名路径；本条目自己装的 T 和指向 T 的软链接不算。"""
    t = AGENTS_DIR / name
    mine = installed_id(t) == sid
    for d in dirs:
        p = d / name
        if not (p.exists() or p.is_symlink()):
            continue
        # 当前项目可能就是家目录，按真实路径认出同一个 T
        if mine and (os.path.realpath(str(d)) == os.path.realpath(str(AGENTS_DIR)) or points_to(p, t)):
            continue
        return p
    return None


def valid_name(name):
    return bool(name) and len(name) <= 64 and bool(NAME_RE.match(name))


def apply_prefix(prefix, base):
    if not prefix:
        return base
    if not prefix.endswith("-"):
        prefix += "-"
    return base if base.startswith(prefix) else prefix + base


def slot_problem(name, sid):
    """装到本机之前的名字检查，add 和 sync 共用：命名规范、保留名、全局目录里的同名路径。"""
    if not valid_name(name):
        return "breaks the naming rules (1-64 lowercase letters, digits, or single hyphens)"
    if name in reserved_names():
        return "is a reserved name"
    where = taken_by(name, sid, global_dirs())
    if where:
        return f"clashes with existing directory {where}"
    return None


def name_problem(name, manifest, sid, taken=()):
    """add 选名时的检查：在 slot_problem 之外，再看清单、本次选中的其他项和当前项目的 skill 目录。"""
    if valid_name(name):
        for other_id, e in present(manifest).items():
            if other_id != sid and e["name"] == name:
                return f"is already used by {other_id} in the manifest"
        if name in taken:
            return "clashes with another skill selected in this run"
    problem = slot_problem(name, sid)
    if problem:
        return problem
    where = taken_by(name, sid, project_dirs())
    if where:
        return f"clashes with existing directory {where}"
    return None


def parse_selection(text, count):
    picked = []
    for part in text.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo > hi:
                lo, hi = hi, lo
            nums = range(lo, hi + 1)
        elif part.isdigit():
            nums = [int(part)]
        else:
            raise SkillctlError(f"cannot parse: {part}")
        for n in nums:
            if not 1 <= n <= count:
                raise SkillctlError(f"number out of range: {n}")
            if n not in picked:
                picked.append(n)
    return picked


# ---------- 安装与卸载 ----------

class Report:
    def __init__(self):
        self.lines = []
        self.problems = 0

    def info(self, msg):
        self.lines.append(msg)
        say(msg)

    def problem(self, msg):
        self.problems += 1
        self.lines.append(msg)
        say(f"  ! {msg}")


def copy_skill(src, sid, name, commit):
    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = AGENTS_DIR / f".skillctl-tmp-{name}"
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(str(src), str(tmp), ignore=shutil.ignore_patterns(*IGNORED),
                    ignore_dangling_symlinks=True)
    upstream_name, _ = read_frontmatter(tmp / "SKILL.md")
    if upstream_name != name:
        rewrite_name(tmp / "SKILL.md", name)
    write_marker(tmp, sid, commit)
    target = AGENTS_DIR / name
    if target.exists():
        shutil.rmtree(target)
    os.replace(tmp, target)


def ensure_links(name, report):
    t = AGENTS_DIR / name
    for d in link_dirs():
        l = d / name
        if points_to(l, t):
            continue
        if l.exists() or l.is_symlink():
            report.problem(f"{name}: {l} is taken, did not link it to {t}")
            continue
        d.mkdir(parents=True, exist_ok=True)
        l.symlink_to(t)


def remove_links(t):
    """删除各个链接目录里指向 t 的软链接；不看 ~/.gemini 是否存在，残留的也一并清掉。"""
    for d in (CLAUDE_DIR, GEMINI_DIR):
        remove_link_to(d / t.name, t)


def slot_taken(name, sid, report):
    """新装之前做和 add 相同的名字检查；不通过就 T 和 L 都不装，免得同名却是不同的 skill。"""
    problem = slot_problem(name, sid)
    if problem:
        report.problem(f"{name}: {problem}; installed in neither place")
        return True
    return False


def install_entry(sid, entry, report):
    """让一个 present 条目在本机就位。返回是否做了改动。"""
    repo, path = split_id(sid)
    name = entry["name"]
    if not valid_name(name):
        report.problem(f"{sid}: install name {name!r} breaks the naming rules, skipped")
        return False
    t = AGENTS_DIR / name
    try:
        rdir = ensure_repo(repo)
    except SkillctlError as e:
        report.problem(f"{name}: {e}")
        return False
    src = rdir if path == "." else rdir / path
    if not (src / "SKILL.md").is_file():
        report.problem(f"{name}: {path}/SKILL.md is gone at the repo copy's current commit, keeping the installed version")
        return False
    changed = False

    if entry.get("link"):
        if t.is_symlink():
            if not points_to(t, rdir):
                report.problem(f"{name}: {t} points elsewhere, name conflict")
                return False
        elif t.exists():
            report.problem(f"{name}: {t} exists and was not installed by skillctl, name conflict")
            return False
        else:
            if slot_taken(name, sid, report):
                return False
            AGENTS_DIR.mkdir(parents=True, exist_ok=True)
            t.symlink_to(rdir)
            report.info(f"Linked {name} -> {rdir}")
            changed = True
    else:
        commit = head(rdir)
        if t.is_symlink() or (t.exists() and not t.is_dir()):
            report.problem(f"{name}: {t} is taken, name conflict")
            return False
        if not t.exists():
            if slot_taken(name, sid, report):
                return False
            copy_skill(src, sid, name, commit)
            report.info(f"Installed {name} ({sid})")
            changed = True
        else:
            mk = read_marker(t)
            if not mk or mk.get("id") != sid:
                report.problem(f"{name}: {t} was not installed by this entry, name conflict")
                return False
            if content_hash(t) != mk.get("hash"):
                report.problem(f"{name}: modified locally, not overwritten")
            elif mk.get("commit") != commit:
                copy_skill(src, sid, name, commit)
                report.info(f"Reinstalled {name} at {commit[:7]}")
                changed = True
    ensure_links(name, report)
    return changed


def uninstall_dir(t, sid, name, report, reason):
    """删除 skillctl 安装的目录 t 及指向它的软链接；手改过的保留。"""
    if t.is_symlink():
        t.unlink()
        remove_links(t)
        report.info(f"{reason} {name}")
        return
    mk = read_marker(t)
    if not mk or mk.get("id") != sid:
        return
    if content_hash(t) != mk.get("hash"):
        report.problem(f"{t.name}: modified locally, not removed")
        return
    shutil.rmtree(t)
    remove_links(t)
    report.info(f"{reason} {t.name}")


def installed_id(p):
    """返回 p 处由 skillctl 安装的 skill 标识，不是 skillctl 装的返回 None。"""
    if p.is_symlink():
        dest = Path(os.path.normpath(os.path.join(str(p.parent), os.readlink(p))))
        try:
            rel = dest.relative_to(REPOS).as_posix()
        except ValueError:
            return None
        return f"{rel}:." if REPO_RE.match(rel) else None
    mk = read_marker(p)
    return mk.get("id") if mk else None


def managed_dirs():
    """返回 {目录: skill 标识}，包括复制安装的目录和链接安装的软链接。"""
    out = {}
    if not AGENTS_DIR.is_dir():
        return out
    for p in AGENTS_DIR.iterdir():
        if p.name.startswith("."):
            continue
        sid = installed_id(p)
        if sid:
            out[p] = sid
    return out


def name_winners(manifest, report):
    groups = {}
    for sid, e in present(manifest).items():
        groups.setdefault(e["name"], []).append((stamp_of(e), sid))
    winners = {}
    for name, items in groups.items():
        items.sort()
        winners[items[0][1]] = manifest["skills"][items[0][1]]
        for _, sid in items[1:]:
            report.problem(f"{sid} and {items[0][1]} are both named {name} in the manifest, skipping the later {sid}; rename it with add --as")
    return winners


def reconcile(manifest, report):
    """让本机安装状态与清单一致。"""
    skills = manifest["skills"]
    # 1. removed 条目和改名后留下的旧目录
    for p, sid in managed_dirs().items():
        e = skills.get(sid)
        if e is None:
            report.problem(f"{p.name}: no entry for {sid} in the manifest, reported only, not removed")
        elif e.get("state") == "removed":
            uninstall_dir(p, sid, p.name, report, "Uninstalled")
        elif e.get("name") != p.name:
            uninstall_dir(p, sid, p.name, report, "Removed the pre-rename directory")
    # 2. 仓库副本切到清单记录的提交，再装 present 条目
    winners = name_winners(manifest, report)
    repos = sorted({split_id(sid)[0] for sid in winners})
    failed = set()
    missing = [r for r in repos if not (repo_dir(r) / ".git").exists()]
    for repo, (_, err) in run_parallel(ensure_repo, missing).items():
        if err:
            report.problem(f"{repo}: {err}")
            failed.add(repo)
    before = dump_manifest(manifest)
    ready = {repo for repo in repos if repo not in failed and prepare_repo(manifest, repo, report)}
    if dump_manifest(manifest) != before:
        save_manifest(manifest)
    for sid, e in sorted(winners.items()):
        if split_id(sid)[0] in ready:
            install_entry(sid, e, report)


# ---------- README ----------

def readme_drift():
    """运行仓库自带的 README 校验，返回漂移行；校验通过返回空列表，没有校验脚本返回 None。"""
    checker = WORK / "scripts" / "check-readme-sync.py"
    if not checker.is_file():
        return None
    proc = subprocess.run([sys.executable, str(checker)], cwd=str(WORK),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if proc.returncode == 0:
        return []
    drift = [l.strip() for l in proc.stdout.splitlines() if l.strip().startswith("[")]
    return drift or proc.stdout.strip().splitlines()


def opencode_bin():
    if "SKILLCTL_OPENCODE" in os.environ:
        return os.environ["SKILLCTL_OPENCODE"] or None
    found = shutil.which("opencode")
    if found:
        return found
    fallback = HOME / ".opencode" / "bin" / "opencode"
    return str(fallback) if fallback.is_file() else None


def readme_message(drift, desc_changes=()):
    """给 opencode 的消息：校验报告和缺失 skill 的描述，update 时再加上描述有变化的 skill。
    描述由 skillctl 读好放进来，模型读不到仓库外的 SKILL.md。"""
    lines = []
    if drift:
        lines += ["skills.json 有变化，README 校验报告如下：", ""] + [f"  {d}" for d in drift]
    if desc_changes:
        lines += ([""] if lines else []) + ["以下 skill 升级后，上游 SKILL.md 的 description 有变化：", ""]
        for name, old, new in desc_changes:
            lines += [f"- {name}", f"  旧：{old or '（无）'}", f"  新：{new or '（无）'}"]
    descs = []
    for d in drift:
        m = re.search(r"missing from README: ([A-Za-z0-9._-]+)", d)
        if not m:
            continue
        name = m.group(1)
        for base in (WORK / "skills", AGENTS_DIR):
            desc = read_frontmatter(base / name / "SKILL.md")[1]
            if desc:
                descs.append(f"- {name}：{desc}")
                break
    if descs:
        lines += ["", "缺失 skill 的描述（取自 SKILL.md 的 description）：", ""] + descs
    return "\n".join(lines)


def dirty_files():
    """工作 clone 里有改动或未跟踪的文件，返回 {路径: 内容哈希}，已删除的文件哈希为 None。"""
    if git_dir() is None:
        return {}
    out = git(["-c", "core.quotePath=false", "status", "--porcelain", "-uall"], cwd=WORK, check=False).stdout
    files = {}
    for line in out.splitlines():
        rel = line[3:].split(" -> ")[-1].strip('"')
        p = WORK / rel
        files[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return files


def run_opencode(exe, message):
    """返回 (输出, 失败原因或 None)。"""
    try:
        # opencode run 在 stdin 不是终端时会读到 EOF 并拼进消息，不关掉就一直等。
        # 它按 PWD 而不是进程的工作目录定位项目，所以用 --dir 指明，否则在别处运行时找不到 agent
        proc = subprocess.Popen([exe, "run", "--dir", str(WORK), "--agent", README_AGENT, message],
                                cwd=str(WORK), env=dict(os.environ, PWD=str(WORK)),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, start_new_session=True)
    except OSError as e:
        return "", str(e)
    try:
        output, _ = proc.communicate(timeout=OPENCODE_TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        output, _ = proc.communicate()
        return output, f"timed out after {OPENCODE_TIMEOUT}s"
    return output, (f"exit code {proc.returncode}" if proc.returncode else None)


def update_readme(drift, desc_changes=()):
    """调用 opencode 按漂移和描述变化修改 README，不提交；返回改完后剩下的漂移，
    找不到 opencode 或 agent 定义时返回 None。"""
    exe = opencode_bin()
    if not exe or not README_AGENT_FILE.is_file():
        return None
    reasons = ([f"{len(drift)} drift(s)"] if drift else []) + \
        ([f"{len(desc_changes)} upstream description change(s)"] if desc_changes else [])
    say(f"README needs updating ({', '.join(reasons)}); asking opencode to update it, this can take a few minutes...")
    before = dirty_files()
    output, failure = run_opencode(exe, readme_message(drift, desc_changes))
    log = DATA / "update-readme.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(output, encoding="utf-8")
    if failure:
        warn(f"Note: opencode did not finish ({failure}); its output is in {log}")
    after = dirty_files()
    others = sorted(p for p in set(before) | set(after) if p != "README.md" and before.get(p) != after.get(p))
    if others:
        warn("Warning: opencode changed files other than README.md, review them: " + ", ".join(others))
    left = readme_drift() or []
    if left:
        say("README is still out of sync; fix these by hand or run skillctl update-readme again:")
        for line in left:
            say(f"  {line}")
    elif before.get("README.md") == after.get("README.md"):
        say("opencode left README unchanged and the check passes")
    else:
        say("README updated and the check passes; review it with git diff README.md before committing")
    return left


def remind_readme(desc_changes=()):
    """清单变化或 update 升级后检查 README：校验有漂移，或有 skill 的上游描述变了（desc_changes，
    元素为 (安装名, 旧描述, 新描述)）。设置了 SKILLCTL_UPDATE_README 就调用 opencode 修改，
    否则只提醒；README 只在主力机维护，副机改了也推不出去。不影响退出码。"""
    drift = readme_drift()
    if drift is None or not (drift or desc_changes):
        return
    if os.environ.get("SKILLCTL_UPDATE_README") != "1":
        say("Note: README may be out of date; on the main Mac, update it by hand or let skillctl do it with opencode:")
    elif update_readme(drift, desc_changes) is None:
        say("Note: README may be out of date and opencode was not found; update it by hand:")
    else:
        return
    for line in drift:
        say(f"  {line}")
    for name, _, _ in desc_changes:
        say(f"  [description] {name}: upstream description changed, check its purpose in README")


# ---------- 命令 ----------

def ensure_bin_link():
    target = SCRIPT
    if BIN_LINK.is_symlink() or BIN_LINK.exists():
        if not points_to(BIN_LINK, target):
            warn(f"Note: {BIN_LINK} is taken, did not point it to {target}")
        return
    BIN_LINK.parent.mkdir(parents=True, exist_ok=True)
    BIN_LINK.symlink_to(target)
    say(f"Created command link {BIN_LINK} -> {target}")
    if str(BIN_LINK.parent) not in os.environ.get("PATH", "").split(os.pathsep):
        warn(f"Note: {BIN_LINK.parent} is not on PATH; add it to run skillctl by name")


def run_rules_hook():
    """sync 结束时让 sync-rules 按本机记录比对项目、补全局规则软链接或给出提示；出错只提醒，不影响 sync。"""
    if not SYNC_RULES.is_file():
        return
    try:
        r = subprocess.run([sys.executable, str(SYNC_RULES), "after-sync"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        warn(f"Note: rules check did not run ({e})")
        return
    if r.stdout.strip():
        say(r.stdout.rstrip())
    if r.returncode != 0:
        warn(f"Note: rules check exited with code {r.returncode}")


def cmd_sync(args=None):
    pull_work()
    manifest = load_manifest()
    report = Report()
    reconcile(manifest, report)
    print_unmanaged()
    run_rules_hook()
    if report.problems:
        say(f"sync finished with {report.problems} problem(s) to resolve")
    return 1 if report.problems else 0


def print_list(repo, skills, manifest):
    installed = {split_id(sid)[1]: e["name"] for sid, e in present(manifest).items() if split_id(sid)[0] == repo}
    reserved = reserved_names()
    for i, (path, name, desc) in enumerate(skills, start=1):
        if path in installed:
            state = f"installed as {installed[path]}"
        elif not valid_name(name):
            state = "invalid name"
        elif name in reserved:
            state = "reserved"
        elif name_problem(name, manifest, f"{repo}:{path}"):
            state = "name taken"
        else:
            state = ""
        say(f"{i:>3}. {name or '(no name)'}  [{path}]  {state}")
        if desc:
            say(f"     {desc[:100]}")


def cmd_add(args):
    repo = args.repo
    if not REPO_RE.match(repo):
        raise SkillctlError("repository must be owner/repo")
    if args.as_name and args.prefix:
        raise SkillctlError("--as and --prefix cannot be used together")
    pull_work()
    manifest = load_manifest()
    report = Report()
    reconcile(manifest, report)

    # 已有 skill 在用的仓库沿用清单记录的版本，免得顺带升级它们；新仓库用默认分支最新提交
    pinned = repo in repos_in_use(manifest) and pin_of(manifest, repo)
    fresh = not (repo_dir(repo) / ".git").exists()
    rdir = ensure_repo(repo)
    if pinned:
        checkout(rdir, pinned)
        commit = git(["log", "-1", "--format=%h %cd", "--date=short"], cwd=rdir).stdout.strip()
        say(f"{repo} already has skills in use, installing from the pinned version {commit}; to get the latest upstream, run skillctl update {repo} first")
    elif not fresh:
        try:
            checkout(rdir, fetch_latest(rdir))
        except SkillctlError as e:
            warn(f"Note: {repo}: {e}; using the repo copy as is")
    skills = discover(rdir)
    if not skills:
        raise SkillctlError(f"no SKILL.md found in {repo}")

    interactive = False
    if args.skill:
        wanted = [s.strip() for s in args.skill.split(",") if s.strip()]
        chosen = []
        for w in wanted:
            w = w.rstrip("/") or w
            hit = [s for s in skills if s[0] == w] or [s for s in skills if s[1] == w]
            if not hit:
                raise SkillctlError(f"{repo} has no {w}; available: " + ", ".join(s[1] or s[0] for s in skills))
            if len(hit) > 1:
                raise SkillctlError(f"{repo} has several skills named {w}; use a path instead: " + ", ".join(s[0] for s in hit))
            if hit[0] not in chosen:
                chosen.append(hit[0])
    else:
        print_list(repo, skills, manifest)
        if not is_tty():
            say("stdin is not a terminal, nothing installed. Choose skills with --skill")
            return 2
        if args.link:
            raise SkillctlError("--link requires --skill")
        interactive = True
        if len(skills) == 1:
            chosen = skills
        else:
            text = ask("Numbers to install (e.g. 1,3,5-7), Enter to cancel: ")
            if not text:
                say("Cancelled")
                return 0
            chosen = [skills[n - 1] for n in parse_selection(text, len(skills))]
    if args.as_name and len(chosen) != 1:
        raise SkillctlError("--as takes a single skill")
    if args.link and len(chosen) != 1:
        raise SkillctlError("--link takes a single skill")

    existing = {split_id(sid)[1]: sid for sid in present(manifest) if split_id(sid)[0] == repo}
    prefix = args.prefix
    new_items = [c for c in chosen if c[0] not in existing]
    if interactive and not prefix and len(new_items) > 1:
        prefix = ask("Common prefix (e.g. gstack-), Enter for none: ")

    plan, taken, refused = [], [], 0
    for path, upstream, _ in chosen:
        sid = f"{repo}:{path}"
        if path in existing and not args.as_name:
            say(f"{upstream or path} is already installed as {manifest['skills'][sid]['name']}, skipping")
            continue
        if args.as_name:
            name = args.as_name
        elif not upstream:
            raise SkillctlError(f"{path}/SKILL.md has no name; set the install name with --as")
        else:
            name = apply_prefix(prefix, upstream)
        problem = name_problem(name, manifest, sid, taken)
        while problem and interactive:
            alias = ask(f"{name} {problem}. Alias, or Enter to skip: ")
            if not alias:
                break
            name = alias
            problem = name_problem(name, manifest, sid, taken)
        if problem:
            report.problem(f"{name}: {problem}, not installed")
            refused += 1
            continue
        taken.append(name)
        plan.append((sid, name))

    if not plan:
        return 1 if refused else 0
    if interactive:
        for sid, name in plan:
            say(f"  {name}  ←  {sid}")
        if ask("Install? [y/N] ").lower() not in ("y", "yes"):
            say("Cancelled")
            return 0

    stamp = now()
    for sid, name in plan:
        entry = {"name": name, "state": "present", "updated_at": stamp}
        if args.link:
            entry["link"] = True
        old = manifest["skills"].get(sid)
        if old and old.get("state") == "present" and old.get("link") and not args.link:
            entry["link"] = True
        manifest["skills"][sid] = entry
    if not pinned:
        set_pin(manifest, repo, head(rdir), stamp)
    save_manifest(manifest)
    reconcile(manifest, report)
    remind_readme()
    return 1 if (refused or report.problems) else 0


def cmd_remove(args):
    pull_work()
    manifest = load_manifest()
    hits = [sid for sid, e in present(manifest).items() if e["name"] == args.name]
    if not hits:
        raise SkillctlError(f"no skill named {args.name} in the manifest; skills not managed by skillctl are left alone")
    stamp = now()
    for sid in hits:
        manifest["skills"][sid] = dict(manifest["skills"][sid], state="removed", updated_at=stamp)
    save_manifest(manifest)
    report = Report()
    reconcile(manifest, report)
    remind_readme()
    return 1 if report.problems else 0


def cmd_merge(args):
    pull_work()
    src = Path(args.file).expanduser()
    if not src.is_file():
        raise SkillctlError(f"file not found: {src}")
    other = parse_manifest(src.read_text(encoding="utf-8"), src)
    manifest = load_manifest()
    merged, changed = merge_manifests(manifest, other)
    if not changed:
        say("Nothing to merge")
    else:
        say(f"The merge brings {len(changed)} change(s):")
        for sid in sorted(changed):
            say("  " + describe_change(sid, manifest["skills"].get(sid), merged["skills"][sid]))
        if not args.yes:
            if not is_tty():
                say("stdin is not a terminal, nothing merged. Review the changes, then re-run with --yes")
                return 2
            if ask("Merge, then install and uninstall to match? [y/N] ").lower() not in ("y", "yes"):
                say("Cancelled, the manifest and installed skills are unchanged")
                return 0
    save_manifest(merged)
    report = Report()
    reconcile(merged, report)
    if changed:
        remind_readme()
    return 1 if report.problems else 0


def cmd_update(args):
    pull_work()
    manifest = load_manifest()
    report = Report()
    reconcile(manifest, report)
    by_repo = {}
    for sid, e in present(manifest).items():
        by_repo.setdefault(split_id(sid)[0], []).append((sid, e))
    if args.repo:
        if args.repo not in by_repo:
            raise SkillctlError(f"no skills from {args.repo} in the manifest")
        by_repo = {args.repo: by_repo[args.repo]}

    upgraded = 0
    desc_changes = []
    own = self_repo(manifest)
    local = [repo for repo in sorted(by_repo) if (repo_dir(repo) / ".git").exists()]
    latest = run_parallel(lambda repo: fetch_latest(repo_dir(repo)), local)
    for repo in local:
        rdir = repo_dir(repo)
        new, err = latest[repo]
        if err:
            report.problem(f"{repo}: {err}")
            continue
        old = head(rdir)
        if old == new:
            continue
        say(f"{repo}: {old[:7]} -> {new[:7]}")
        changed_ids, descs = set(), []
        for sid, e in sorted(by_repo[repo]):
            path = split_id(sid)[1]
            spec = [] if path == "." else ["--", path]
            files = git(["diff", "--name-only", old, new] + spec, cwd=rdir).stdout.split()
            if not files:
                continue
            changed_ids.add(sid)
            gone = git(["cat-file", "-e", f"{new}:{'' if path == '.' else path + '/'}SKILL.md"],
                       cwd=rdir, check=False).returncode != 0
            say(f"  {e['name']}: {len(files)} file(s) changed" + (", the skill was deleted upstream" if gone else ""))
            old_desc, new_desc = description_at(rdir, old, path), description_at(rdir, new, path)
            if not gone and old_desc != new_desc:
                descs.append((e["name"], old_desc, new_desc))
            for f in files[:10]:
                say(f"    {f}")
            if len(files) > 10:
                say(f"    ... and {len(files) - 10} more")
        if repo == own:
            # 任何 skill 目录有变化都推进版本，add 才能装到最新的；只改清单、README、文档不推进
            dirs, added, removed = skill_dirs(rdir, old, new)
            if skills_changed(rdir, old, new, dirs) is False:
                say(f"  no skill changed, keeping {old[:7]}")
                continue
            in_use = paths_in_use(manifest, repo)
            for path in added:
                say(f"  new skill upstream: {path}; add it with skillctl add {repo} --skill {path}")
            for path in removed:
                if path not in in_use:
                    say(f"  deleted upstream: {path}")
        try:
            checkout(rdir, new)
        except SkillctlError as e:
            report.problem(f"{repo}: {e}")
            continue
        set_pin(manifest, repo, new)
        save_manifest(manifest)
        upgraded += 1
        desc_changes += descs
        for sid, e in by_repo[repo]:
            t = AGENTS_DIR / e["name"]
            mk = read_marker(t)
            if sid in changed_ids or e.get("link") or not mk or mk.get("id") != sid:
                install_entry(sid, e, report)
            elif content_hash(t) == mk.get("hash"):
                write_marker(t, sid, new)
    if upgraded:
        say(f"Pinned new versions of {upgraded} repo(s) in the manifest; commit and push it, and the other Mac installs the same versions on sync")
    if desc_changes:
        remind_readme(sorted(desc_changes))
    return 1 if report.problems else 0


def cmd_list(args):
    manifest = load_manifest()
    rows = []
    for sid, e in sorted(present(manifest).items(), key=lambda x: x[1]["name"]):
        t = AGENTS_DIR / e["name"]
        if e.get("link"):
            state = "linked" if t.is_symlink() else "missing"
            commit = ""
            rdir = repo_dir(split_id(sid)[0])
            if (rdir / ".git").exists():
                commit = head(rdir)[:7]
        else:
            mk = read_marker(t)
            if not mk or mk.get("id") != sid:
                state, commit = ("missing" if not t.exists() else "conflict"), ""
            else:
                commit = mk.get("commit", "")[:7]
                state = "ok" if content_hash(t) == mk.get("hash") else "modified"
        rows.append((e["name"], sid, commit, state))
    width = max((len(r[0]) for r in rows), default=4)
    for name, sid, commit, state in rows:
        say(f"{name:<{width}}  {commit:<7}  {state:<8}  {sid}")
    say(f"{len(rows)} managed")
    print_unmanaged()
    return 0


def print_unmanaged():
    extra = unmanaged_skills()
    if not extra:
        return
    say()
    say(f"Unmanaged skills ({len(extra)}, not in the manifest, skillctl leaves them alone):")
    width = max(len(n) for n in extra)
    for name, (where, detail, hint) in sorted(extra.items()):
        say(f"{name:<{width}}  {where}  {detail}".rstrip())
        if hint:
            say(f"{'':<{width}}  to manage it: move the directory to a backup, then run {hint}")


def openskills_source(directory):
    """从 openskills 留下的 .openskills.json 读出 (owner/repo, 仓库内路径)。"""
    f = directory / ".openskills.json"
    if not f.is_file():
        return None
    try:
        meta = json.loads(f.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    m = re.search(r"github\.com[/:]([^/\s]+)/([^/\s#]+?)(?:\.git)?/?$", meta.get("repoUrl") or "")
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2)}", (meta.get("subpath") or "").strip("/") or "."


def unmanaged_skills():
    """列出各个全局目录里不归 skillctl 管的 skill。

    返回 {名字: (所在目录, 说明, 建议的 add 命令或 None)}。
    """
    managed = set(managed_dirs())
    found = {}
    for label, base in (("~/.agents/skills", AGENTS_DIR), ("~/.claude/skills", CLAUDE_DIR),
                        ("~/.gemini/config/skills", GEMINI_DIR)):
        if not base.is_dir():
            continue
        for p in sorted(base.iterdir()):
            if p.name.startswith(".") or not (p / "SKILL.md").is_file():
                continue
            if p in managed or any(points_to(p, t) for t in managed):
                continue
            found.setdefault(p.name, []).append((label, p))
    out = {}
    for name, items in found.items():
        where = ", ".join(label for label, _ in items)
        detail, hint = "", None
        for _, p in items:
            src = openskills_source(p)
            if src:
                detail = f"source {src[0]}:{src[1]}"
                hint = f"skillctl add {src[0]} --skill {src[1]}"
                break
        if not detail:
            links = sorted({os.readlink(str(p)) for _, p in items if p.is_symlink()})
            detail = f"symlink to {', '.join(links)}" if links else "source unknown"
        out[name] = (where, detail, hint)
    return out


def check_issues():
    issues = []
    up = None
    # 工作 clone
    if git_dir() is not None:
        if pending_path().exists():
            issues.append("the work clone has a pending manifest from an interrupted run; run skillctl sync to merge it")
        if git(["fetch", "--quiet"], cwd=WORK, check=False).returncode != 0:
            issues.append("failed to fetch the work clone, cannot tell whether it is behind")
        up = upstream_ref()
        if up:
            counts = git(["rev-list", "--left-right", "--count", f"HEAD...{up}"], cwd=WORK).stdout.split()
            ahead, behind = int(counts[0]), int(counts[1])
            if behind:
                issues.append(f"the work clone is {behind} commit(s) behind; run skillctl sync")
            if ahead:
                issues.append(f"the work clone has {ahead} unpushed commit(s)")
        if git(["status", "--porcelain", "--", "skills.json"], cwd=WORK).stdout.strip():
            issues.append("skills.json has uncommitted changes (main Mac: not committed and pushed yet; second Mac: changes not yet merged on the main Mac)")

    # 清单与安装状态
    manifest = load_manifest()
    names = {}
    for sid, e in present(manifest).items():
        names.setdefault(e["name"], []).append(sid)
    for name, sids in names.items():
        if len(sids) > 1:
            issues.append(f"{', '.join(sids)} are all named {name} in the manifest")
    for sid, e in present(manifest).items():
        name = e["name"]
        if not valid_name(name):
            issues.append(f"{sid}: install name {name!r} breaks the naming rules")
            continue
        t = AGENTS_DIR / name
        rdir = repo_dir(split_id(sid)[0])
        if e.get("link"):
            if not points_to(t, rdir):
                issues.append(f"{name}: not link-installed as the manifest says; run skillctl sync")
        else:
            mk = read_marker(t)
            if not t.exists():
                issues.append(f"{name}: not installed; run skillctl sync")
            elif not mk or mk.get("id") != sid:
                issues.append(f"{name}: {t} was not installed by this entry, name conflict")
            elif content_hash(t) != mk.get("hash"):
                issues.append(f"{name}: modified locally")
            elif mk.get("commit") != pin_of(manifest, split_id(sid)[0]):
                issues.append(f"{name}: installed version differs from the pinned version; run skillctl sync")
        if t.exists():
            for d in link_dirs():
                l = d / name
                if not points_to(l, t):
                    issues.append(f"{name}: {l} does not point to {t}")
    for p, sid in managed_dirs().items():
        e = manifest["skills"].get(sid)
        if e is None:
            issues.append(f"{p.name}: no entry for {sid} in the manifest")
        elif e.get("state") == "removed" or e.get("name") != p.name:
            issues.append(f"{p.name}: removed or renamed in the manifest; run skillctl sync")

    # 名字冲突、失效软链接、目录名与 name 不一致
    groups = {}
    for d in scan_dirs():
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.name.startswith("."):
                continue
            if p.is_symlink() and not p.exists():
                issues.append(f"broken symlink: {p}")
                continue
            if not (p / "SKILL.md").is_file():
                continue
            groups.setdefault(p.name, []).append(p)
            fm_name, _ = read_frontmatter(p / "SKILL.md")
            if fm_name and fm_name != p.name:
                issues.append(f"{p}: directory name differs from name ({fm_name})")
    for name, paths in sorted(groups.items()):
        distinct = {}
        for p in paths:
            real = os.path.realpath(str(p))
            if real not in distinct:
                distinct[real] = content_hash(Path(real))
        if len(set(distinct.values())) > 1:
            issues.append(f"name conflict {name}: " + ", ".join(str(p) for p in paths))

    # 仓库版本与上游更新；查询上游并发进行
    repos = sorted(repos_in_use(manifest))
    own = self_repo(manifest)
    remotes = run_parallel(
        lambda repo: git(["ls-remote", f"{GIT_BASE}{repo}", "HEAD"], check=False, timeout=LS_REMOTE_TIMEOUT),
        [repo for repo in repos if pin_of(manifest, repo)])
    for repo in repos:
        pin, rdir = pin_of(manifest, repo), repo_dir(repo)
        if not pin:
            issues.append(f"{repo}: no pinned version in the manifest; run skillctl sync")
            continue
        if (rdir / ".git").exists() and head(rdir) != pin:
            issues.append(f"{repo}: repo copy is not at the pinned version; run skillctl sync")
        if repo == own and up:
            changed = skills_changed(WORK, pin, up, skill_dirs(WORK, pin, up)[0])
            if changed is not None:
                if skills_changed(WORK, pin, up, paths_in_use(manifest, repo)):
                    issues.append(f"{repo}: skills in use changed upstream; run skillctl update {repo} to upgrade")
                elif changed:
                    issues.append(f"{repo}: skills not in use changed upstream; run skillctl update {repo} "
                                  "so that add installs the latest")
                continue
        remote = remotes[repo][0]
        if remote.returncode != 0 or not remote.stdout.strip():
            issues.append(f"{repo}: failed to query upstream, cannot tell whether it has updates")
        elif remote.stdout.split()[0] != pin:
            issues.append(f"{repo}: upstream has updates; run skillctl update {repo} to upgrade")
    return issues


def cmd_update_readme(args):
    drift = readme_drift()
    if drift is None:
        raise SkillctlError(f"{WORK / 'scripts' / 'check-readme-sync.py'} not found")
    if not drift:
        say("README is in sync with the manifest")
        return 0
    left = update_readme(drift)
    if left is None:
        raise SkillctlError(f"opencode not found, or {README_AGENT_FILE} is missing")
    return 1 if left else 0


def cmd_check(args):
    issues = check_issues()
    for i in issues:
        say(f"  ! {i}")
    say(f"{len(issues)} problem(s) found" if issues else "All checks passed")
    return 1 if issues else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="skillctl", description="Manage skills across agents and machines")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("add", help="pick and install skills from a GitHub repository")
    p.add_argument("repo", help="owner/repo")
    p.add_argument("--skill", help="skills to install, by name or path in the repository, comma separated")
    p.add_argument("--as", dest="as_name", help="install name for a single skill; on an installed skill, renames it")
    p.add_argument("--prefix", help="prefix for the skills newly installed in this run")
    p.add_argument("--link", action="store_true", help="symlink the repo copy root as the skill directory")
    p = sub.add_parser("remove", help="uninstall a skill and mark it removed in the manifest")
    p.add_argument("name", help="install name")
    sub.add_parser("sync", help="pull the work clone, merge the manifest, and make installs match it")
    p = sub.add_parser("merge", help="merge another machine's manifest")
    p.add_argument("file")
    p.add_argument("-y", "--yes", action="store_true", help="merge without asking")
    p = sub.add_parser("update", help="fetch the latest upstream, reinstall changed skills, and pin the new versions")
    p.add_argument("repo", nargs="?")
    sub.add_parser("list", help="list managed and unmanaged skills")
    sub.add_parser("check", help="read-only health check")
    sub.add_parser("update-readme", help="have opencode fix README drift from the manifest, without committing")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    handlers = {"add": cmd_add, "remove": cmd_remove, "sync": cmd_sync, "merge": cmd_merge,
                "update": cmd_update, "list": cmd_list, "check": cmd_check,
                "update-readme": cmd_update_readme}
    try:
        ensure_bin_link()
        return handlers[args.command](args)
    except SkillctlError as e:
        warn(f"Error: {e}")
        return 1
    except KeyboardInterrupt:
        warn("Interrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
