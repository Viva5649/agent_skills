#!/usr/bin/env python3
"""sync-rules：在工作 clone 的 rules/ 与本机的规则文件之间同步。

rules/ 下有三份文件：AGENTS.md（全局 AGENTS.md）、coding-rules.md、GEMINI.md。

- 有项目的机器：用 set-project 登记项目路径，再用 to-project / to-repo 双向复制，check 只读比对。
  - 项目 AGENTS.md 与 rules/AGENTS.md 只同步 <!-- shared:名称 --> 与 <!-- /shared --> 之间的共享块。
  - 项目的编程指导思想 = 一行一级标题 + rules/coding-rules.md。
  - 项目 GEMINI.md 与 rules/GEMINI.md 逐字相同。
  - 项目 .claude/rules/dispatch-workers.md 从项目 GEMINI.md 的「## 派发给执行者」截到文末生成。
- 用全局规则的机器：install 把 ~/.agents、~/.codex、~/.gemini/config、~/.qoder 下的规则文件
  软链接到 rules/；install --skip 记下本机不装。
- skillctl sync 结束时调用 after-sync：按本机记录比对项目、补软链接，或提示怎么选。

只依赖 git 和 Python 3.9 标准库。
"""

import argparse
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve()
WORK = SCRIPT.parent.parent
RULES = WORK / "rules"
R_AGENTS = RULES / "AGENTS.md"
R_CODING = RULES / "coding-rules.md"
R_GEMINI = RULES / "GEMINI.md"

HOME = Path.home()
DATA = HOME / ".local" / "share" / "agent-skills"
PROJECT_RECORD = DATA / "rules-project"
INSTALL_RECORD = DATA / "rules-install"

P_AGENTS = "AGENTS.md"
P_GEMINI = "GEMINI.md"
P_CODING = "系统规则/强制规则/强制规则_编程指导思想.md"
P_DISPATCH = ".claude/rules/dispatch-workers.md"
CODING_TITLE = "# 强制规则_编程指导思想\n\n"
DISPATCH_HEADING = "## 派发给执行者"
DISPATCH_NOTE = ("<!-- 由 agent_skills 的 scripts/sync-rules.py 从 GEMINI.md 的「派发给执行者」一节生成；"
                 "改 GEMINI.md 后运行 sync-rules.py，不要直接编辑本文件。 -->\n\n")

BLOCK_RE = re.compile(r"^<!-- shared:([a-z0-9-]+) -->\n(.*?)^<!-- /shared -->$", re.S | re.M)
DIFF_LINES = 40


class RulesError(Exception):
    pass


def say(msg=""):
    print(msg, flush=True)


def read(p):
    return p.read_text(encoding="utf-8")


def git_status(path):
    """返回 path 在所属仓库里的未提交状态，干净时为空字符串。"""
    r = subprocess.run(["git", "status", "--porcelain", "--", path.name], cwd=str(path.parent),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode != 0:
        raise RulesError(f"{path.parent} is not inside a git repository")
    return r.stdout.strip()


# ---------- 共享块 ----------

def blocks(text, where):
    """返回 {块名: 内容}，按出现顺序；同名块出现两次视为错误。"""
    out = {}
    for m in BLOCK_RE.finditer(text):
        if m.group(1) in out:
            raise RulesError(f"{where}: shared block {m.group(1)} appears twice")
        out[m.group(1)] = m.group(2)
    return out


def replace_blocks(target, target_where, source, source_where):
    """用 source 的共享块内容替换 target 里的同名块，两边块名必须一致。"""
    src = blocks(source, source_where)
    dst = blocks(target, target_where)
    if set(src) != set(dst):
        missing = sorted(set(src) - set(dst))
        extra = sorted(set(dst) - set(src))
        parts = []
        if missing:
            parts.append(f"missing in {target_where}: {', '.join(missing)}")
        if extra:
            parts.append(f"missing in {source_where}: {', '.join(extra)}")
        raise RulesError("shared blocks differ; " + "; ".join(parts))
    return BLOCK_RE.sub(lambda m: f"<!-- shared:{m.group(1)} -->\n{src[m.group(1)]}<!-- /shared -->", target)


# ---------- 派生内容 ----------

def dispatch_from(gemini, where):
    lines = gemini.splitlines(keepends=True)
    idx = [i for i, l in enumerate(lines) if l.rstrip("\n") == DISPATCH_HEADING]
    if len(idx) != 1:
        raise RulesError(f"{where}: expected exactly one line '{DISPATCH_HEADING}'")
    body = "".join(lines[idx[0]:])
    return DISPATCH_NOTE + (body if body.endswith("\n") else body + "\n")


def coding_to_project(text):
    return CODING_TITLE + text


def coding_to_repo(text, where):
    if not text.startswith(CODING_TITLE):
        raise RulesError(f"{where}: does not start with '{CODING_TITLE.strip()}'")
    return text[len(CODING_TITLE):]


# ---------- 项目 ----------

def recorded_project():
    if PROJECT_RECORD.is_file():
        text = PROJECT_RECORD.read_text(encoding="utf-8").strip()
        return Path(text) if text else None
    return None


def validate_project(p):
    if not p.is_dir():
        raise RulesError(f"{p} is not a directory")
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(p),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode != 0 or Path(r.stdout.strip()).resolve() != p.resolve():
        raise RulesError(f"{p} is not the root of a git repository")
    agents = p / P_AGENTS
    if not agents.is_file() or not blocks(read(agents), str(agents)):
        raise RulesError(f"{agents} has no shared blocks")


def project_root(arg):
    if arg:
        p = Path(arg).expanduser().resolve()
    else:
        p = recorded_project()
        if p is None:
            raise RulesError(f"no project registered; run: python3 {SCRIPT} set-project <path>")
    validate_project(p)
    return p


def plan_to_project(p):
    return {
        p / P_AGENTS: replace_blocks(read(p / P_AGENTS), str(p / P_AGENTS), read(R_AGENTS), str(R_AGENTS)),
        p / P_GEMINI: read(R_GEMINI),
        p / P_CODING: coding_to_project(read(R_CODING)),
        p / P_DISPATCH: dispatch_from(read(R_GEMINI), str(R_GEMINI)),
    }


def plan_to_repo(p):
    return {
        R_AGENTS: replace_blocks(read(R_AGENTS), str(R_AGENTS), read(p / P_AGENTS), str(p / P_AGENTS)),
        R_GEMINI: read(p / P_GEMINI),
        R_CODING: coding_to_repo(read(p / P_CODING), str(p / P_CODING)),
        p / P_DISPATCH: dispatch_from(read(p / P_GEMINI), str(p / P_GEMINI)),
    }


def apply(plan, force):
    changed = [path for path, text in plan.items() if not path.is_file() or read(path) != text]
    if not changed:
        say("Already in sync")
        return 0
    if not force:
        dirty = [path for path in changed if path.exists() and git_status(path)]
        if dirty:
            for path in dirty:
                say(f"  ! {path} has uncommitted changes")
            say("Nothing written; commit or discard those changes first, or rerun with --force")
            return 1
    for path in changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(plan[path], encoding="utf-8")
        say(f"Wrote {path}")
    return 0


def diff(a, b, a_name, b_name):
    lines = list(difflib.unified_diff(a.splitlines(), b.splitlines(), a_name, b_name, lineterm=""))
    if len(lines) > DIFF_LINES:
        lines = lines[:DIFF_LINES] + [f"... ({len(lines) - DIFF_LINES} more diff lines)"]
    return "\n".join("      " + l for l in lines)


def project_issues(p):
    """比对项目与 rules/，返回 [(说明, 差异)]。"""
    issues = []
    pa, ra = read(p / P_AGENTS), read(R_AGENTS)
    pb, rb = blocks(pa, str(p / P_AGENTS)), blocks(ra, str(R_AGENTS))
    for name in sorted(set(pb) | set(rb)):
        if name not in pb or name not in rb:
            side = p / P_AGENTS if name not in pb else R_AGENTS
            issues.append((f"shared block {name} is missing in {side}", ""))
        elif pb[name] != rb[name]:
            issues.append((f"shared block {name} differs", diff(rb[name], pb[name], f"rules/AGENTS.md#{name}",
                                                                 f"{P_AGENTS}#{name}")))
    pairs = [
        (R_GEMINI, p / P_GEMINI, read(R_GEMINI)),
        (R_CODING, p / P_CODING, coding_to_project(read(R_CODING))),
    ]
    for rpath, ppath, expected in pairs:
        actual = read(ppath) if ppath.is_file() else ""
        if actual != expected:
            issues.append((f"{ppath.relative_to(p)} differs from rules/{rpath.name}",
                           diff(expected, actual, f"rules/{rpath.name}", str(ppath.relative_to(p)))))
    if (p / P_GEMINI).is_file():
        expected = dispatch_from(read(p / P_GEMINI), str(p / P_GEMINI))
        actual = read(p / P_DISPATCH) if (p / P_DISPATCH).is_file() else ""
        if actual != expected:
            issues.append((f"{P_DISPATCH} is out of date with {P_GEMINI}", ""))
    return issues


# ---------- 全局软链接 ----------

def install_links():
    links = []
    for d in (HOME / ".agents", HOME / ".codex", HOME / ".gemini" / "config", HOME / ".qoder"):
        links.append((d / "AGENTS.md", R_AGENTS))
        links.append((d / "coding-rules.md", R_CODING))
    links.append((HOME / ".gemini" / "config" / "GEMINI.md", R_GEMINI))
    return links


def points_to(link, target):
    if not link.is_symlink():
        return False
    dest = os.path.normpath(os.path.join(str(link.parent), os.readlink(str(link))))
    return dest == str(target)


def ensure_links(quiet=False):
    """补齐软链接，返回问题数。内容相同的普通文件换成软链接，其余占用只报告。"""
    problems = 0
    for link, target in install_links():
        if points_to(link, target):
            continue
        if link.is_symlink():
            say(f"  ! {link} points elsewhere ({os.readlink(str(link))}), left as is")
            problems += 1
        elif link.exists():
            if link.is_file() and link.read_bytes() == target.read_bytes():
                link.unlink()
                link.symlink_to(target)
                say(f"Replaced {link} (same content) with a link to {target}")
            else:
                say(f"  ! {link} exists with different content, left as is; compare it with {target}, "
                    f"remove it, then run: python3 {SCRIPT} install")
                problems += 1
        else:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(target)
            say(f"Linked {link} -> {target}")
    return problems


def install_state():
    return INSTALL_RECORD.read_text(encoding="utf-8").strip() if INSTALL_RECORD.is_file() else ""


def write_record(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")


# ---------- 命令 ----------

def cmd_set_project(args):
    p = Path(args.path).expanduser().resolve()
    validate_project(p)
    write_record(PROJECT_RECORD, str(p))
    say(f"Registered project {p}")
    return 0


def cmd_to_project(args):
    return apply(plan_to_project(project_root(args.project)), args.force)


def cmd_to_repo(args):
    return apply(plan_to_repo(project_root(args.project)), args.force)


def report_project(p):
    issues = project_issues(p)
    for title, detail in issues:
        say(f"  ! {title}")
        if detail:
            say(detail)
    return issues


def cmd_check(args):
    problems = 0
    p = Path(args.project).expanduser().resolve() if args.project else recorded_project()
    if p is not None:
        validate_project(p)
        problems += len(report_project(p))
    if install_state() == "installed":
        for link, target in install_links():
            if not points_to(link, target):
                say(f"  ! {link} does not point to {target}; run: python3 {SCRIPT} install")
                problems += 1
    if p is None and install_state() != "installed":
        say("Nothing to check: no project registered and global rule links not installed")
        return 0
    say(f"{problems} problem(s) found" if problems else "Rules are in sync")
    return 1 if problems else 0


def cmd_install(args):
    if args.skip:
        write_record(INSTALL_RECORD, "skipped")
        say("Recorded that this machine does not use global rule files; skillctl sync will stop reminding")
        return 0
    problems = ensure_links()
    write_record(INSTALL_RECORD, "installed")
    say(f"install finished with {problems} problem(s) to resolve" if problems else "Global rule links are in place")
    return 1 if problems else 0


def cmd_after_sync(args):
    """skillctl sync 结束时调用，只做与本机记录相符的事。"""
    p = recorded_project()
    if p is not None:
        try:
            validate_project(p)
            issues = project_issues(p)
        except RulesError as e:
            say(f"Note: rules check skipped: {e}")
            issues = []
        if issues:
            say(f"Rules differ between {p} and {RULES}:")
            for title, _ in issues:
                say(f"  ! {title}")
            say(f"  Run python3 {SCRIPT} check for the diff, then to-project or to-repo")
    state = install_state()
    if state == "installed":
        ensure_links()
    elif state != "skipped" and p is None:
        say("Note: global rule files are not set up on this machine.")
        say("  To link AGENTS.md, coding-rules.md and GEMINI.md into ~/.agents, ~/.codex, ~/.gemini/config and ~/.qoder:")
        say(f"    python3 {SCRIPT} install")
        say("  If this machine has the personal_ai_infrastructure project, register it instead:")
        say(f"    python3 {SCRIPT} set-project <path>")
        say("  To stop this reminder on a machine that should not have global rules:")
        say(f"    python3 {SCRIPT} install --skip")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sync-rules", description="Sync rule files between rules/ and this machine")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("set-project", help="register this machine's project path")
    p.add_argument("path")
    for name, text in (("to-project", "copy rules/ into the project"), ("to-repo", "copy the project into rules/")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--project", help="project path for this run, instead of the registered one")
        p.add_argument("--force", action="store_true", help="write even if a target has uncommitted changes")
    p = sub.add_parser("check", help="read-only comparison of the project and the global links")
    p.add_argument("--project", help="project path for this run, instead of the registered one")
    p = sub.add_parser("install", help="link global rule files to rules/")
    p.add_argument("--skip", action="store_true", help="record that this machine does not use global rule files")
    sub.add_parser("after-sync", help="called by skillctl sync")
    args = parser.parse_args(argv)
    handlers = {"set-project": cmd_set_project, "to-project": cmd_to_project, "to-repo": cmd_to_repo,
                "check": cmd_check, "install": cmd_install, "after-sync": cmd_after_sync}
    if args.command not in handlers:
        parser.print_help()
        return 2
    try:
        return handlers[args.command](args)
    except RulesError as e:
        print(f"Error: {e}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
