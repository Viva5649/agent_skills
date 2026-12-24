#!/usr/bin/env python3
"""Record and review workspace changes made during a worker run."""

import argparse
import ctypes
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time

LARGE = 50_000_000
DAY = 86400
FLAGS = {"may-shrink", "may-delete"}
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*(.*?)\s*$")
SYNTAX = "Add one scope block, for example:\n```change-scope\nsrc/auth.py\nsrc/old.py may-delete\n```"


class GuardError(Exception):
    pass


def scope_block(path):
    blocks, fence = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = FENCE.fullmatch(line)
        if fence is None:
            if match:
                fence, info = match.groups()
                if info == "change-scope":
                    blocks.append([])
        elif match and not match[2] and match[1][0] == fence[0] and len(match[1]) >= len(fence):
            fence = None
        elif info == "change-scope":
            blocks[-1].append(line)
    if fence and info == "change-scope":
        raise GuardError(f"Unclosed change-scope block in {path}")
    if len(blocks) > 1:
        raise GuardError(f"More than one change-scope block in {path}")
    return blocks[0] if blocks else None


def read_scope(args):
    if args.read_only:
        return []
    try:
        lines = scope_block(args.contract)
        if lines is None and args.fallback_contract:
            lines = scope_block(args.fallback_contract)
        if lines is None:
            raise GuardError("Missing change-scope block")
        rules = []
        for line in lines:
            pattern = line.strip()
            if not pattern or pattern.startswith("#"):
                continue
            flags = set()
            while pattern:
                parts = pattern.rsplit(None, 1)
                token = parts[-1]
                if not token.startswith("may-"):
                    break
                if token not in FLAGS:
                    raise GuardError(f"Unknown scope flag {token!r}")
                flags.add(token)
                pattern = parts[0] if len(parts) == 2 else ""
            parts = [part for part in pattern.split("/") if part not in ("", ".")]
            if (pattern.startswith(("/", "\\\\")) or re.match(r"^[a-zA-Z]:[/\\]", pattern)
                    or ".." in parts or "\0" in pattern):
                raise GuardError(f"Expected a workspace-relative pattern, got {pattern!r}")
            glob_parts = parts + (["**"] if pattern.endswith("/") else [])
            while len(glob_parts) > 1 and glob_parts[0] == "**":
                glob_parts = glob_parts[1:]
            if not parts or (len(glob_parts) == 1 and set(glob_parts[0]) == {"*"}):
                raise GuardError(f"Scope pattern is too broad: {pattern!r}")
            rules.append(["/".join(parts) + ("/" if pattern.endswith("/") else ""), sorted(flags)])
        if not rules:
            raise GuardError("Empty change-scope block")
        return rules
    except (GuardError, OSError, UnicodeError) as exc:
        raise GuardError(f"{exc}\n{SYNTAX}") from exc


def compile_scope(rules):
    compiled = []
    for pattern, flags in rules:
        if pattern.endswith("/"):
            pattern += "**"
        # A complete **/ component may match zero directory levels.
        parts = re.split(r"((?<![^/])\*\*/|\*\*|[*?])", pattern)
        glob = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
        regex = "".join(glob.get(part, re.escape(part)) for part in parts)
        compiled.append((re.compile(regex, re.S), flags))
    return compiled


def scope_flags(rules, name):
    matches = [flags for pattern, flags in rules if pattern.fullmatch(name)]
    return set().union(*matches) if matches else None


def git(repo, *args, optional=False, output=subprocess.PIPE, env=None):
    proc = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                          stdout=output, stderr=subprocess.PIPE, env=env)
    if proc.returncode and not optional:
        raise GuardError(f"Git {args[0]} failed in {repo}: {os.fsdecode(proc.stderr).strip()}")
    return proc.stdout if not proc.returncode else b""


def git_line(repo, *args, **kwargs):
    return os.fsdecode(git(repo, *args, **kwargs)).removesuffix("\n")


def git_path(repo, *args):
    path = git_line(repo, "rev-parse", *args)
    return (Path(repo) / path).resolve()


def git_refs(repo):
    refs = {"HEAD": git_line(repo, "rev-parse", "--verify", "-q", "HEAD", optional=True),
            "current branch": git_line(repo, "symbolic-ref", "-q", "HEAD", optional=True)}
    for row in git(repo, "for-each-ref", "--format=%(refname)%00%(objectname)").split(b"\n"):
        if row:
            name, oid = os.fsdecode(row).split("\0")
            refs[name] = oid
    return refs


def base_tree(repo, base):
    entries = {}
    for row in git(repo, "ls-tree", "-rz", base).split(b"\0"):
        if row:
            meta, name = os.fsdecode(row).split("\t", 1)
            mode, _, oid = meta.split()
            if mode != "160000":
                entries[name] = (mode, oid)
    return entries


def index_paths(repo):
    tracked, links = set(), set()
    for row in git(repo, "ls-files", "--stage", "-z").split(b"\0"):
        if row:
            meta, name = os.fsdecode(row).split("\t", 1)
            (links if meta.startswith("160000 ") else tracked).add(name)
    return tracked - links, links


def repo_record(path, prefix="", scratch=True):
    refs = git_refs(path)
    return {"path": str(path), "common": str(git_path(path, "--git-common-dir")), "prefix": prefix,
            "scratch": scratch, "refs": refs,
            "base": refs["HEAD"] or git_line(path, "hash-object", "-t", "tree", os.devnull)}


def repos_under(root, extras):
    repos = {}

    def add(path, prefix="", scratch=True):
        if str(path) in repos:
            return
        repos[str(path)] = repo_record(path, prefix, scratch)
        for name in sorted(index_paths(path)[1]):
            sub = path / name
            if (sub / ".git").exists() and git_path(sub, "--show-toplevel") == sub:
                add(sub, prefix + name + "/", scratch=False)

    add(root)
    for extra in extras:
        path = git_path(extra, "--show-toplevel")
        linked = git_path(path, "--git-dir") != git_path(path, "--git-common-dir")
        prefix = path.relative_to(root).as_posix() + "/" if not linked and root in path.parents else ""
        add(path, prefix, scratch=linked)
    return list(repos.values())


def excluded(repo, name):
    return repo["scratch"] and (name == ".scratch" or name.startswith(".scratch/"))


def untracked(repo):
    return {os.fsdecode(name) for name in git(repo, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
            if name and not name.endswith(b"/")}


def working_path(repo, name):
    path = Path(repo) / name
    # A worker may replace a parent directory with a symlink.
    if any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(repo)):
        raise NotADirectoryError(str(path))
    return path


def fingerprint(repo, name):
    try:
        path = working_path(repo, name)
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return {"kind": "absent"}, None
    except OSError:
        return {"kind": "unreadable"}, None
    mode = info.st_mode
    if stat.S_ISDIR(mode):
        return {"kind": "absent"}, None
    result = {"kind": "link" if stat.S_ISLNK(mode) else "file",
              "permissions": stat.S_IMODE(mode), "executable": bool(mode & stat.S_IXUSR), "size": info.st_size}
    try:
        if result["kind"] == "link":
            data = os.fsencode(os.readlink(path))
        elif not stat.S_ISREG(mode):
            raise OSError("Unsupported file type")
        elif info.st_size > LARGE:
            with path.open("rb") as stream:
                result["binary"] = b"\0" in stream.read(8192)
            result["fingerprint"] = [info.st_size, info.st_mtime_ns]
            return result, None
        else:
            data = path.read_bytes()
    except OSError:
        result.update(kind="unreadable", fingerprint=[info.st_size, info.st_mtime_ns])
        return result, None
    result.update(fingerprint=hashlib.sha256(data).hexdigest(), binary=b"\0" in data)
    return result, data


def same_version(left, right):
    return all(left.get(key) == right.get(key) for key in ("kind", "fingerprint", "executable"))


def git_changes(repo):
    return {os.fsdecode(name) for name in git(
        repo["path"], "-c", "core.fileMode=true", "diff", "--name-only", "--no-renames",
        "--no-ext-diff", "--ignore-submodules=all", "-z", repo["base"], "--"
    ).split(b"\0") if name}


def copy_version(path, destination):
    if not path.is_symlink() and path.stat().st_size > LARGE:
        if sys.platform != "darwin":
            return False
        # cp -c silently deep-copies when cloning fails.
        clonefile = ctypes.CDLL(None).clonefile
        return clonefile(os.fsencode(path), os.fsencode(destination), 0) == 0
    shutil.copy2(path, destination, follow_symlinks=False)
    return True


def same_blob(data, oid):
    digest = hashlib.sha1() if len(oid) == 40 else hashlib.sha256()
    digest.update(f"blob {len(data)}\0".encode("ascii"))
    digest.update(data)
    return digest.hexdigest() == oid


def record_files(run, repo, number):
    path = repo["path"]
    tree = base_tree(path, repo["base"])
    tracked, links = index_paths(path)
    files, dirty = {}, None
    for name in sorted((tree.keys() | tracked | untracked(path)) - links):
        if excluded(repo, name):
            continue
        before, data = fingerprint(path, name)
        files[name] = before
        if before["kind"] not in ("file", "link"):
            continue
        mode, oid = tree.get(name, ("", ""))
        expected_mode = "120000" if before["kind"] == "link" else "100755" if before["executable"] else "100644"
        if oid and mode == expected_mode:
            if data is not None and same_blob(data, oid):
                before["object"] = oid
            elif data is None:
                if dirty is None:
                    dirty = git_changes(repo)
                if name not in dirty:
                    before["object"] = oid
        if "object" not in before:
            backup = Path("backup") / f"{number}-{len(files)}"
            destination = run / backup
            try:
                if before["kind"] == "link":
                    destination.symlink_to(os.fsdecode(data))
                elif data is not None:
                    destination.write_bytes(data)
                elif not copy_version(working_path(path, name), destination):
                    continue
                before["backup"] = backup.as_posix()
            except OSError:
                pass
    return files


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, indent=2)
            stream.write("\n")
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rules_text(scope, allow_docs):
    lines = ["## Change Limits (checked automatically after your run)"]
    if scope:
        lines.append("Allowed paths:")
        lines.extend("- `" + " ".join([pattern, *flags]) + "`" for pattern, flags in scope)
    else:
        lines.append("- Read-only: change no files outside `.scratch/`.")
    lines += [
        "- Do not create, modify, rename, or delete any other files except under `.scratch/`.",
        "- Do not remove or condense existing content unless the task asks for it. Keep edits local instead of rewriting a file.",
        "- If the task cannot be done within these limits, stop and explain it in the summary.",
        "- Do not change Git state. Leave edits uncommitted.",
    ]
    if not allow_docs:
        lines.append('- Do not create, modify, or delete `.md` or `.html` files outside `.scratch/`. '
                     'List any needed edits under "Docs To Update" in the final response.')
    return "\n".join(lines) + "\n"


def before(args):
    scope = read_scope(args)
    root = git_path(args.root, "--show-toplevel")
    repos = repos_under(root, args.extra_repo)
    home = Path(repos[0]["common"]) / "worker-guard"
    # Keep backups out of the working tree so git clean, searches, and sandboxed workers cannot reach them.
    home.mkdir(mode=0o700, exist_ok=True)
    started = time.time()
    for entry in home.iterdir():
        try:
            if entry.is_dir() and not entry.is_symlink() and started - entry.stat().st_mtime > 14 * DAY:
                shutil.rmtree(entry)
        except FileNotFoundError:
            pass
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S")
    run = Path(tempfile.mkdtemp(prefix=f"{stamp}-{os.getpid()}-", dir=home))
    try:
        (run / "backup").mkdir()
        for number, repo in enumerate(repos):
            repo["files"] = record_files(run, repo, number)
        write_json(run / "state.json", {"started": started, "label": args.label, "scope": scope,
                                       "allow_docs": args.allow_docs, "repos": repos})
        (run / "rules.md").write_text(rules_text(scope, args.allow_docs), encoding="utf-8")
    except BaseException:
        shutil.rmtree(run)
        raise
    print(run)
    return 0


def parallel_runs(run, state, ended):
    parallels = []
    for other in sorted(run.parent.iterdir()):
        if other == run:
            continue
        try:
            sibling = read_json(other / "state.json")
        except (FileNotFoundError, NotADirectoryError):
            continue
        try:
            report = read_json(other / "report.json")
            sibling_ended = report["ended"]
        except FileNotFoundError:
            if ended - sibling["started"] >= DAY:
                continue
            report = None
            sibling_ended = ended
        if sibling["started"] <= ended and sibling_ended >= state["started"]:
            repos = {repo["path"] for repo in sibling["repos"]}
            versions = None
            if report is not None:
                repos.update(report["new_worktrees"])
                versions = {(entry["repo"], entry["name"]): entry["after"] for entry in report["changes"]}
            parallels.append((sibling["label"], repos, compile_scope(sibling["scope"]), versions))
    return parallels


def git_version(repo, name, version, destination, attr_source=None):
    path, oid = repo["path"], version["object"]
    if version["kind"] == "file" and (Path(path) / ".git").exists():
        env = dict(os.environ, GIT_ATTR_SOURCE=attr_source) if attr_source else None
        try:
            with destination.open("wb") as stream:
                git(path, "cat-file", "--filters", f"--path={name}", oid, output=stream, env=env)
        except GuardError:
            if attr_source:
                raise
        else:
            size = destination.stat().st_size
            if "fingerprint" not in version or (
                size == version["size"] and (size > LARGE or
                                             hashlib.sha256(destination.read_bytes()).hexdigest() == version["fingerprint"])
            ):
                return
    with destination.open("wb") as stream:
        git(repo["common"], "--git-dir=.", "cat-file", "blob", oid, output=stream)


def content_path(run, repo, name, version, temporary, *, current=False):
    kind = version["kind"]
    if kind == "absent":
        temporary.touch()
    elif kind == "link":
        if current:
            target = os.readlink(working_path(repo["path"], name))
        elif "backup" in version:
            target = os.readlink(run / version["backup"])
        elif "object" in version:
            git_version(repo, name, version, temporary)
            return temporary
        else:
            return None
        temporary.write_bytes(os.fsencode(target))
    elif kind == "file":
        if current:
            return working_path(repo["path"], name)
        if "backup" in version:
            return run / version["backup"]
        if "object" not in version:
            return None
        git_version(repo, name, version, temporary)
    else:
        return None
    return temporary


def new_worktree_files(run, repo):
    path, base = repo["path"], repo["base"]
    tree = base_tree(path, base)
    files = {}
    with tempfile.TemporaryDirectory(dir=run) as temp:
        original = Path(temp) / "before"
        for name in (git_changes(repo) | untracked(path)) - index_paths(path)[1]:
            if excluded(repo, name):
                continue
            if name not in tree:
                files[name] = {"kind": "absent"}
                continue
            mode, oid = tree[name]
            kind = "link" if mode == "120000" else "file"
            version = {"object": oid, "kind": kind, "executable": mode != "100644"}
            git_version(repo, name, version, original, attr_source=base)
            info = original.stat()
            with original.open("rb") as stream:
                data = stream.read() if info.st_size <= LARGE else None
                binary = b"\0" in (data if data is not None else stream.read(8192))
            version.update(size=info.st_size, binary=binary,
                           fingerprint=hashlib.sha256(data).hexdigest() if data is not None else None)
            if data is not None and not same_blob(data, oid):
                backup = Path("backup") / f"worktree-{len(files)}"
                original.replace(run / backup)
                version["backup"] = backup.as_posix()
            files[name] = version
    return files


def text_size(path):
    chars, lines = 0, 0
    with path.open("r", encoding="utf-8", errors="surrogateescape", newline="\n") as stream:
        for line in stream:
            lines += 1
            chars += sum(not char.isspace() for char in line)
    return chars, lines


def diff_header(name):
    if any(ord(char) < 32 or char in '"\\' or 0xDC80 <= ord(char) <= 0xDCFF for char in name):
        return json.dumps(name, ensure_ascii=False).encode("utf-8", "backslashreplace")
    return os.fsencode(name) + (b"\t" if " " in name else b"")


def measure_hunks(diff):
    parts = re.split(rb"^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", diff, flags=re.M)[1:]
    deleted = added = lost = 0
    removed_hunks = []
    for index in range(0, len(parts), 2):
        start, body = parts[index:index + 2]
        removed = inserted = removed_chars = inserted_chars = 0
        preview = ""
        for line in body.split(b"\n"):
            if line.startswith((b"-", b"+")):
                text = line[1:].decode("utf-8", "surrogateescape")
                chars = sum(not char.isspace() for char in text)
                if line.startswith(b"-"):
                    removed += 1
                    removed_chars += chars
                    if not preview:
                        preview = text.strip()[:80]
                else:
                    inserted += 1
                    inserted_chars += chars
        loss = max(0, removed_chars - inserted_chars)
        deleted += removed
        added += inserted
        lost += loss
        if removed:
            first = int(start)
            removed_hunks.append({"start": first, "end": first + removed - 1, "preview": preview,
                                  "lost_chars": loss, "deleted_lines": removed})
    return deleted, added, lost, removed_hunks


def measure_diff(old_path, new_path, name, old, new, patch):
    result = subprocess.run(
        ["git", "diff", "--no-index", "--no-color", "--no-ext-diff", "--no-textconv", "--text",
         "--diff-algorithm=myers", "--no-indent-heuristic", "--unified=0", "--", str(old_path), str(new_path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if result.returncode not in (0, 1):
        raise GuardError(f"Could not diff {name!r}: {os.fsdecode(result.stderr).strip()}")
    match = re.search(rb"^@@ ", result.stdout, re.M)
    hunks = re.sub(rb"^(@@ [^\n]*? @@)[^\n]*", rb"\1", result.stdout[match.start():], flags=re.M) if match else b""
    a, b = diff_header("a/" + name), diff_header("b/" + name)
    modes = {"absent": b"000000", "link": b"120000"}
    old_mode, new_mode = (modes.get(version["kind"], b"100755" if version.get("executable") else b"100644")
                          for version in (old, new))
    if old_mode != new_mode:
        patch.write(b"diff --git " + a.rstrip(b"\t") + b" " + b.rstrip(b"\t") + b"\n")
        if old_mode == modes["absent"]:
            patch.write(b"new file mode " + new_mode + b"\n")
            a = b"/dev/null"
        elif new_mode == modes["absent"]:
            patch.write(b"deleted file mode " + old_mode + b"\n")
            b = b"/dev/null"
        else:
            patch.write(b"old mode " + old_mode + b"\nnew mode " + new_mode + b"\n")
    if hunks:
        patch.write(b"--- " + a + b"\n+++ " + b + b"\n" + hunks)
    return measure_hunks(hunks)


def finding(entry, kind, message, **details):
    entry["findings"].append({"kind": kind, "message": message, **details})


def largest_removals(hunks, metric):
    return sorted((hunk for hunk in hunks if hunk[metric]), key=lambda hunk: -hunk[metric])[:3]


def changed_file(run, repo, name, old, new, scope, allow_docs, parallels, patch):
    path = repo["path"]
    scoped_name = repo["prefix"] + name
    flags = scope_flags(scope, scoped_name)
    restorable = old["kind"] == "absent" or "backup" in old or "object" in old
    entry = {"path": str(Path(path) / name), "repo": path, "name": name, "before": old, "after": new,
             "common": repo["common"], "backup_available": restorable, "findings": [], "deleted_lines": None, "added_lines": None}
    if flags is None:
        flags = set()
        for label, repos, rules, versions in parallels:
            if path not in repos or scope_flags(rules, scoped_name) is None:
                continue
            if versions is not None:
                version = versions.get((path, name))
                if version is None or not same_version(version, new):
                    continue
            entry["parallel_run"] = label
            break
        else:
            finding(entry, "out-of-scope", f"{scoped_name!r} matches no allowed pattern.")
    owned_elsewhere = "parallel_run" in entry
    if not owned_elsewhere and not allow_docs and name.lower().endswith((".md", ".html")):
        finding(entry, "document", "Document edits require --allow-docs.")
    if (not owned_elsewhere and old["kind"] != "absent" and new["kind"] == "absent"
            and "may-delete" not in flags):
        finding(entry, "deleted", "The pre-run file is gone and has no may-delete permission.")
    may_shrink = owned_elsewhere or bool(flags & FLAGS)
    binary = old.get("binary") or new.get("binary")
    if binary:
        entry.update(deleted_lines=0, added_lines=0, binary=True)
        if not may_shrink and old.get("size", 0) and new.get("size", 0) * 2 <= old["size"]:
            finding(entry, "shrunk", f"Binary size dropped from {old['size']} to {new.get('size', 0)} bytes (at least 50%).")
    elif restorable and new["kind"] != "unreadable":
        with tempfile.TemporaryDirectory(dir=run) as temp:
            left = content_path(run, repo, name, old, Path(temp) / "before")
            right = content_path(run, repo, name, new, Path(temp) / "after", current=True)
            deleted, added, lost, hunks = measure_diff(left, right, scoped_name, old, new, patch)
            entry.update(deleted_lines=deleted, added_lines=added, lost_chars=lost)
            if not may_shrink and old["kind"] == "file" and (lost >= 300 or deleted >= 50):
                chars, lines = text_size(left)
                if lost >= 300 and (lost * 10 >= chars or lost >= 2000):
                    finding(entry, "shrunk", f"Lost {lost} non-whitespace characters across diff hunks ({chars} before).",
                            removed_hunks=largest_removals(hunks, "lost_chars"))
                if deleted >= 50 and deleted * 2 >= lines:
                    finding(entry, "rewritten", f"Deleted {deleted} of {lines} pre-run lines.",
                            removed_hunks=largest_removals(hunks, "deleted_lines"))
    return entry


def ref_changes(repo, seen, active):
    path, common = repo["path"], repo["common"]
    changes = []
    new = git_refs(path) if active else git_refs(common) if Path(common).is_dir() else {}
    if not active:
        new.update(HEAD="", **{"current branch": ""})
    old = repo["refs"]
    for name in sorted(old.keys() | new.keys()):
        if old.get(name) == new.get(name):
            continue
        shared = name.startswith("refs/") and not name.startswith(("refs/bisect/", "refs/worktree/", "refs/rewritten/"))
        key = (repo["common"], name)
        if shared and key in seen:
            continue
        if shared:
            seen.add(key)
        if name.startswith("refs/remotes/") and name in new:
            reflog = git_line(path if active else common, "reflog", "show", "-1", "--format=%H%x00%gs", name, optional=True)
            oid, _, message = reflog.partition("\0")
            if oid == new[name] and re.match(r"^(fetch|pull)(?: |:)", message):
                continue
        def describe(value):
            return value if value.startswith("refs/") else value[:12]
        old_value = describe(old.get(name) or ("(detached)" if name == "current branch" else "(none)"))
        new_value = describe(new.get(name) or ("(detached)" if name == "current branch" else "(none)"))
        entry = {"path": f"refs: {path} {name} {old_value} -> {new_value}", "findings": []}
        finding(entry, "git", "Git state changed. Undoing it needs the user's approval.")
        changes.append(entry)
    return changes


def report_entries(report):
    return report["changes"] + report["git"]


def unresolved(report):
    return [entry for entry in report_entries(report) if entry["findings"] and "resolution" not in entry]


def print_name(name):
    return name if all(char.isprintable() for char in name) else repr(name)


def print_findings(entries):
    if entries:
        print("Findings:")
    for entry in entries:
        print(f"  {print_name(entry['path'])}")
        for item in entry["findings"]:
            print(f"    {item['kind']}: {item['message']}")
            for hunk in item.get("removed_hunks", []):
                preview = "".join(char if char.isprintable() else ascii(char)[1:-1] for char in hunk["preview"])
                print(f"      removed lines {hunk['start']}-{hunk['end']}: {preview}")
        if entry.get("backup_available") is False:
            print("    No backup is available for this file.")


def print_report(run, report):
    print(f"Changed files ({len(report['changes'])}):")
    for entry in report["changes"]:
        deleted, added = entry["deleted_lines"], entry["added_lines"]
        counts = "-? +? (line counts unavailable)" if deleted is None else f"-{deleted} +{added}"
        if entry.get("binary"):
            counts += " (binary)"
        parallel = f" (belongs to parallel run {entry['parallel_run']})" if "parallel_run" in entry else ""
        print(f"  {counts} {print_name(entry['path'])}{parallel}")
    findings = unresolved(report)
    print_findings(findings)
    if findings:
        command = [sys.executable, "-B", str(Path(__file__).resolve())]
        print("Read each file's diff first; accept one file at a time with its own reason.")
        print(shlex.join([*command, "accept", "--run", str(run), "--reason", "REASON", "--", "PATH"]))
        if any(entry.get("backup_available") for entry in findings):
            print(shlex.join([*command, "restore", "--run", str(run), "--", "PATH"]))
    print(f"Diff: {run / 'changes.diff'}")
    print("Edits made by the user meanwhile are listed too.")


def after(args, run):
    if (run / "report.json").exists():
        raise GuardError(f"after already ran for {run}; use status to review unresolved findings")
    state = read_json(run / "state.json")
    repos = state["repos"]
    worktrees = []
    if args.new_worktree:
        path = git_path(args.new_worktree, "--show-toplevel")
        root = repos[0]
        new = repo_record(path)
        if new["common"] != root["common"] or any(repo["path"] == str(path) for repo in repos):
            raise GuardError("--new-worktree must be a new linked worktree of the starting repository")
        new.update(base=root["base"], refs=dict(root["refs"], **{"current branch": ""}))
        new["files"] = new_worktree_files(run, new)
        repos.append(new)
        worktrees.append(str(path))
    ended = time.time()
    parallels = parallel_runs(run, state, ended)
    scope = compile_scope(state["scope"])
    changes, refs, seen = [], [], set()
    with (run / "changes.diff").open("wb") as patch:
        for repo in repos:
            path = repo["path"]
            recorded = repo["files"]
            names = set(recorded)
            active = not Path(path).is_symlink() and (Path(path) / ".git").exists()
            if active and path not in worktrees:
                tracked, links = index_paths(path)
                names.update((tracked | untracked(path)) - links)
            for name in sorted(names):
                if excluded(repo, name):
                    continue
                old = recorded.get(name, {"kind": "absent"})
                new, _ = fingerprint(path, name)
                if same_version(old, new):
                    continue
                changes.append(changed_file(run, repo, name, old, new, scope, state["allow_docs"], parallels, patch))
            refs.extend(ref_changes(repo, seen, active))
    report = {"ended": ended, "new_worktrees": worktrees, "changes": changes, "git": refs}
    write_json(run / "report.json", report)
    print_report(run, report)
    return 4 if unresolved(report) else 0


def restore(run, entries):
    for entry in entries:
        if "repo" not in entry:
            raise GuardError(f"{entry['path']}: undoing Git changes needs the user's approval")
        if not entry["backup_available"]:
            raise GuardError(f"{entry['path']}: no backup is available")
    with tempfile.TemporaryDirectory(dir=run) as temp:
        prepared = []
        for number, entry in enumerate(entries):
            repo, name, old = entry["repo"], entry["name"], entry["before"]
            path = working_path(repo, name)
            if path.is_dir() and not path.is_symlink() and any(path.iterdir()):
                raise GuardError(f"{path}: restore the files inside this directory first")
            source = content_path(run, {"path": repo, "common": entry["common"]},
                                  name, old, Path(temp) / str(number))
            prepared.append((path, old, source))
        replaced = run / "replaced"
        for path, _, _ in prepared:
            if path.is_symlink() or path.is_file():
                replaced.mkdir(exist_ok=True)
                target = Path(tempfile.mkdtemp(dir=replaced)) / path.name
                if not copy_version(path, target):
                    shutil.copy2(path, target)
            elif path.exists() and not path.is_dir():
                raise GuardError(f"{path}: could not back up this file type")
        for path, old, source in prepared:
            if old["kind"] == "absent":
                if path.is_symlink() or path.is_file():
                    path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            # Stage on the destination filesystem before replacing the worker's version.
            with tempfile.TemporaryDirectory(dir=path.parent) as staging:
                target = Path(staging) / "original"
                if old["kind"] == "link":
                    target.symlink_to(os.fsdecode(source.read_bytes()))
                    if "permissions" in old and stat.S_IMODE(target.lstat().st_mode) != old["permissions"]:
                        os.chmod(target, old["permissions"], follow_symlinks=False)
                else:
                    if not copy_version(source, target):
                        shutil.copy2(source, target)
                    target.chmod(old.get("permissions", 0o755 if old["executable"] else 0o644))
                if path.is_dir() and not path.is_symlink():
                    path.rmdir()
                target.replace(path)


def resolve(args, run, report):
    if args.action == "accept" and not args.reason.strip():
        raise GuardError("accept needs a non-blank --reason")
    entries = {entry["path"]: entry for entry in report_entries(report)}
    if args.action == "accept":
        paths = [args.path]
        entries = {path: entry for path, entry in entries.items() if entry["findings"]}
    else:
        paths = list(dict.fromkeys(args.paths))
    for path in paths:
        if path not in entries:
            raise GuardError(f"Unknown {('finding' if args.action == 'accept' else 'changed file')}: {path!r}")
    selected = [entries[path] for path in paths]
    if args.action == "restore":
        restore(run, selected)
    for entry in selected:
        entry["resolution"] = ({"action": "accepted", "reason": args.reason} if args.action == "accept"
                               else {"action": "restored"})
    write_json(run / "report.json", report)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("before")
    start.add_argument("--root", type=Path, required=True)
    start.add_argument("--contract", type=Path, required=True)
    start.add_argument("--fallback-contract", type=Path)
    start.add_argument("--extra-repo", type=Path, action="append", default=[])
    start.add_argument("--read-only", action="store_true")
    start.add_argument("--allow-docs", action="store_true")
    start.add_argument("--label", default="unlabeled")
    for action in ("after", "status", "accept", "restore"):
        command = commands.add_parser(action)
        command.add_argument("--run", type=Path, required=True)
        if action == "after":
            command.add_argument("--new-worktree", type=Path)
        if action == "accept":
            command.add_argument("--reason", required=True)
            command.add_argument("path", metavar="PATH")
        if action == "restore":
            command.add_argument("paths", nargs="+", metavar="PATH")
    args = parser.parse_args()
    try:
        if args.action == "before":
            return before(args)
        run = args.run.resolve()
        if not (run / "state.json").is_file():
            raise GuardError(f"No worker guard run at {run}")
        with (run / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if args.action == "after":
                return after(args, run)
            if not (run / "report.json").exists():
                raise GuardError(f"No report yet for {run}; run after first")
            report = read_json(run / "report.json")
            if args.action == "status":
                entries = unresolved(report)
                if entries:
                    print_findings(entries)
                    return 4
                print("No unresolved findings.")
                return 0
            return resolve(args, run, report)
    except (GuardError, OSError, ValueError) as exc:
        print(f"Worker guard: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
