#!/usr/bin/env python3
"""Exercise the standalone guard against temporary Git repositories."""

import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import unittest

SKILLS = Path(__file__).resolve().parents[1] / "skills"
GUARD = SKILLS / "dispatch-codex-worker/scripts/worker_guard.py"


class GuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.contract = self.base / "task"
        self.env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t",
                        GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_EMAIL="t@example.invalid",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q", "-b", "main")
        self.write("app.py", "x = 1\n")
        self.write("other.py", "x = 2\n")
        self.write("guide.MD", "docs\n")
        self.commit()

    def git(self, *args, repo=None):
        return subprocess.run(["git", "-C", str(repo or self.repo), *map(str, args)],
                              check=True, capture_output=True, text=True, env=self.env).stdout.strip()

    def write(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        return path

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def cli(self, action, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", str(GUARD), action, *map(str, args)],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def start(self, scope="app.py", *args):
        self.contract.write_text(f"```change-scope\n{scope}\n```\n", encoding="utf-8")
        result = self.cli("before", "--root", self.repo, "--contract", self.contract, *args)
        run = Path(result.stdout.strip())
        self.assertEqual(run.parent, self.repo / ".git/worker-guard")
        self.assertEqual(stat.S_IMODE(run.stat().st_mode), 0o700)
        return run

    def finish(self, run, *args, expected=0):
        result = self.cli("after", "--run", run, *args, expected=expected)
        self.assertIn(str(run / "changes.diff"), result.stdout)
        self.assertIn("Edits made by the user", result.stdout)
        return json.loads((run / "report.json").read_text())

    def paths(self, report):
        return {entry["path"]: entry for entry in report["changes"] + report["git"]}

    def kinds(self, report, name):
        return {item["kind"] for item in self.paths(report)[str(self.repo / name)]["findings"]}

    def test_worker_copies_are_identical(self):
        copies = sorted(SKILLS.glob("*/scripts/worker_guard.py"))
        self.assertGreaterEqual(len(copies), 2)
        for copy in copies:
            self.assertEqual(copy.read_bytes(), GUARD.read_bytes(), str(copy))

    def test_clean_in_scope_edit_and_user_edits(self):
        self.write("app.py", "x = 1\nuser line\n")
        self.write("other.py", "unrelated user change\n")
        self.write(".scratch/note.txt", "before\n")
        run = self.start()
        self.write("app.py", "x = 1\nuser line\nworker line\n")
        self.write(".scratch/note.txt", "after\n")
        report = self.finish(run)
        self.assertEqual(list(self.paths(report)), [str(self.repo / "app.py")])
        diff = (run / "changes.diff").read_text()
        self.assertIn("--- a/app.py\n+++ b/app.py", diff)
        self.assertIn("+worker line", diff)
        self.assertNotIn("user line", diff)
        self.assertNotIn("unrelated user change", diff)

    def test_scope_wildcards_and_out_of_scope(self):
        run = self.start("# comment\n\nsrc/a/**/b?.py\nsrc/white space*\nsrc/deep/\nsrc/*.txt")
        inside = ["src/a/b1.py", "src/a/more/folders/b2.py", "src/white space 1", "src/deep/sub/items", "src/top.txt"]
        outside = ["src/a/B3.py", "src/a/b12.py", "src/nested/top.txt"]
        for name in inside + outside:
            self.write(name, "new")
        report = self.finish(run, expected=4)
        for name in inside:
            self.assertEqual(self.kinds(report, name), set())
        for name in outside:
            self.assertEqual(self.kinds(report, name), {"out-of-scope"})

    def test_shrinkage_uses_each_hunk_and_characters(self):
        lines = [f"line {i:03} with some content\n" for i in range(300)]
        self.write("app.py", "".join(lines))
        paragraphs = [f"{i}: " + "a" * 1000 + "\n" for i in range(4)]
        self.write("other.py", "".join(paragraphs))
        self.commit()
        run = self.start("app.py\nother.py")
        self.write("app.py", "".join(lines[:20] + lines[60:] + [f"added {i:03} with some content\n" for i in range(60)]))
        self.write("other.py", "".join(line[:150] + "\n" for line in paragraphs))
        report = self.finish(run, expected=4)
        entries = self.paths(report)
        code = entries[str(self.repo / "app.py")]
        self.assertEqual((code["deleted_lines"], code["added_lines"]), (40, 60))
        self.assertEqual(self.kinds(report, "app.py"), {"shrunk"})
        self.assertEqual(self.kinds(report, "other.py"), {"shrunk"})
        self.assertEqual(entries[str(self.repo / "other.py")]["added_lines"], 4)

    def test_rewrites_and_binary_size(self):
        self.write("app.py", "content stays long\n" * 80)
        data = self.repo / "data.bin"
        data.write_bytes(b"\x00" * 200)
        self.commit()
        run = self.start("app.py\ndata.bin")
        self.write("app.py", "replacement is just as long\n" * 80)
        data.write_bytes(b"\x00" * 100)
        report = self.finish(run, expected=4)
        self.assertEqual(self.kinds(report, "app.py"), {"rewritten"})
        self.assertEqual(self.kinds(report, "data.bin"), {"shrunk"})

    def test_removal_previews_rank_hunks_and_show_original_lines(self):
        kept = [f"keep {index}\n" for index in range(5)]
        lines, ranges = [kept[0]], []
        for index, (count, width) in enumerate(((10, 250), (15, 100), (20, 40), (25, 10)), 1):
            start = len(lines) + 1
            ranges.append((start, start + count - 1))
            lines += ["   \n", f"\tRemoved {index}\t\x1b[31m " + "x" * width + "\n"]
            lines += [f"section {index} line {n}: " + "x" * width + "\n" for n in range(count - 2)]
            lines.append(kept[index])
        self.write("app.py", "".join(lines))
        self.commit()
        run = self.start()
        self.write("app.py", "".join(kept))
        result = self.cli("after", "--run", run, expected=4)
        report = json.loads((run / "report.json").read_text())
        findings = self.paths(report)[str(self.repo / "app.py")]["findings"]
        for item, order in zip(findings, ([0, 1, 2], [3, 2, 1])):
            hunks = item["removed_hunks"]
            self.assertEqual([(hunk["start"], hunk["end"]) for hunk in hunks], [ranges[i] for i in order])
            for hunk, index in zip(hunks, order):
                self.assertTrue(hunk["preview"].startswith(f"Removed {index + 1}\t\x1b[31m"))
                self.assertLessEqual(len(hunk["preview"]), 80)
        self.assertEqual([item["kind"] for item in findings], ["shrunk", "rewritten"])
        self.assertEqual(len(findings[0]["removed_hunks"][0]["preview"]), 80)
        self.assertIn(r"removed lines 2-11: Removed 1\t\x1b[31m", result.stdout)
        self.assertNotIn("\x1b", result.stdout)

    def test_may_flags_and_combined_patterns(self):
        self.write("app.py", "content for the test\n" * 100)
        self.write("other.py", "content for the test\n" * 100)
        self.commit()
        run = self.start("*.py may-shrink\nother.py may-delete")
        self.write("app.py", "tiny\n")
        (self.repo / "other.py").unlink()
        self.finish(run)
        run = self.start("app.py may-shrink")
        (self.repo / "app.py").unlink()
        report = self.finish(run, expected=4)
        self.assertEqual(self.kinds(report, "app.py"), {"deleted"})

    def test_documents_and_read_only(self):
        run = self.start("guide.MD")
        self.write("guide.MD", "changed\n")
        self.assertEqual(self.kinds(self.finish(run, expected=4), "guide.MD"), {"document"})
        run = self.start("guide.MD", "--allow-docs")
        self.write("guide.MD", "changed again\n")
        self.write("index.HTML", "outside\n")
        self.assertEqual(self.kinds(self.finish(run, expected=4), "index.HTML"), {"out-of-scope"})
        self.contract.write_text("no scope")
        run = Path(self.cli("before", "--root", self.repo, "--contract", self.contract, "--read-only").stdout.strip())
        self.write("app.py", "changed\n")
        self.assertEqual(self.kinds(self.finish(run, expected=4), "app.py"), {"out-of-scope"})

    def test_restore_dirty_paths_and_preserve_current_versions(self):
        dirty = self.write("app.py", "user bytes\n")
        dirty.chmod(0o755)
        deleted = self.write("other.py", "original dirty\n")
        untracked = self.write("中文 space\nline.py", "untracked\n")
        opened = self.write("older.py", "committed\n")
        self.git("add", "older.py")
        self.git("commit", "-qm", "older")
        opened.write_text("working tree bytes\n")
        link = self.repo / "user-link"
        link.symlink_to("中文 space\nline.py")
        run = self.start()
        self.git("checkout", "--", "older.py")
        dirty.write_bytes(b"worker\n")
        dirty.chmod(0o644)
        deleted.unlink()
        untracked.write_bytes(b"worker on untracked\n")
        link.unlink()
        link.symlink_to("app.py")
        report = self.finish(run, expected=4)
        paths = [dirty, deleted, untracked, opened, link]
        self.assertEqual(set(self.paths(report)), set(map(str, paths)))
        self.cli("status", "--run", run, expected=4)
        self.cli("restore", "--run", run, dirty, self.repo / "unknown", expected=2)
        self.assertEqual(dirty.read_bytes(), b"worker\n")
        self.cli("restore", "--run", run, *paths)
        self.assertEqual(dirty.read_bytes(), b"user bytes\n")
        self.assertTrue(dirty.stat().st_mode & stat.S_IXUSR)
        self.assertEqual(deleted.read_bytes(), b"original dirty\n")
        self.assertEqual(untracked.read_bytes(), b"untracked\n")
        self.assertEqual(opened.read_bytes(), b"working tree bytes\n")
        self.assertEqual(os.readlink(link), untracked.name)
        saved = {path.name: os.readlink(path) if path.is_symlink() else path.read_text()
                 for path in (run / "replaced").glob("*/*")}
        self.assertEqual(saved, {"app.py": "worker\n", untracked.name: "worker on untracked\n",
                                 "older.py": "committed\n", "user-link": "app.py"})
        self.cli("status", "--run", run)

    def test_executable_only_changes_ignore_git_filemode_config(self):
        app = self.repo / "app.py"
        self.git("config", "core.fileMode", "false")
        run = self.start()
        app.chmod(0o755)
        report = self.finish(run)
        entry = self.paths(report)[str(app)]
        self.assertEqual((entry["deleted_lines"], entry["added_lines"]), (0, 0))
        self.assertIn("new mode 100755", (run / "changes.diff").read_text())
        self.cli("restore", "--run", run, app)
        self.assertFalse(app.stat().st_mode & stat.S_IXUSR)

    def test_restore_preserves_pre_run_permissions(self):
        clean = self.repo / "app.py"
        clean.chmod(0o600)
        dirty = self.write("other.py", "user edit\n")
        dirty.chmod(0o710)
        run = self.start("*.py")
        for path in (clean, dirty):
            path.write_text("worker edit\n")
            path.chmod(0o644)
        self.finish(run)
        self.cli("restore", "--run", run, clean, dirty)
        self.assertEqual(stat.S_IMODE(clean.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(dirty.stat().st_mode), 0o710)

    def test_restore_clean_filtered_file_and_remove_new_file(self):
        self.write(".gitattributes", "app.py text eol=crlf\n")
        self.commit()
        app = self.repo / "app.py"
        app.unlink()
        self.git("checkout", "--", "app.py")
        self.assertEqual(app.read_bytes(), b"x = 1\r\n")
        run = self.start()
        app.write_bytes(b"worker\n")
        extra = self.write("new.py", "created\n")
        self.finish(run, expected=4)
        self.cli("restore", "--run", run, app, extra)
        self.assertEqual(app.read_bytes(), b"x = 1\r\n")
        self.assertFalse(extra.exists())
        self.assertEqual(next((run / "replaced").glob("*/new.py")).read_text(), "created\n")

    def test_newly_ignored_and_unreadable_markers(self):
        self.write("untracked.py", "before\n")
        fifo = self.repo / "other.py"
        fifo.unlink()
        os.mkfifo(fifo)
        run = self.start(".gitignore\nother.py")
        self.write(".gitignore", "untracked.py\n")
        self.write("untracked.py", "after\n")
        fifo.unlink()
        self.write("other.py", "regular file\n")
        report = self.finish(run, expected=4)
        self.assertEqual(self.kinds(report, "untracked.py"), {"out-of-scope"})
        self.assertFalse(self.paths(report)[str(fifo)]["backup_available"])
        self.assertIn("no backup", self.cli("restore", "--run", run, fifo, expected=2).stderr)

    def test_large_binary_uses_stat_fingerprint_and_reports_shrink(self):
        large = self.repo / "large.bin"
        size = 50_000_001
        with large.open("wb") as stream:
            stream.truncate(size)
        run = self.start("large.bin")
        large.write_bytes(b"\0" * 10)
        report = self.finish(run, expected=4)
        entry = self.paths(report)[str(large)]
        self.assertEqual(entry["before"]["fingerprint"][0], size)
        self.assertEqual(self.kinds(report, "large.bin"), {"shrunk"})
        if entry["backup_available"]:
            self.cli("restore", "--run", run, large)
            self.assertEqual(large.stat().st_size, size)
            self.assertEqual(next((run / "replaced").glob("*/large.bin")).read_bytes(), b"\0" * 10)
        else:
            self.assertIn("no backup", self.cli("restore", "--run", run, large, expected=2).stderr)

    def test_scope_errors_and_fallback(self):
        fallback = self.base / "fallback"
        fallback.write_text("```change-scope\napp.py\n```\n")
        invalid = ["missing", "```change-scope\n\n# comment\n```", fallback.read_text() * 2,
                   *[f"```change-scope\n{rule}\n```" for rule in
                     ["*", "**", "**/*", "./", ".", "/", "../app.py", "src/../app.py", "/app.py",
                      "C:\\app.py", "app.py may-go may-delete"]]]
        for contract in invalid:
            with self.subTest(contract=contract):
                self.contract.write_text(contract)
                error = self.cli("before", "--root", self.repo, "--contract", self.contract, expected=2)
                self.assertIn("```change-scope", error.stderr)
        self.assertFalse((self.repo / ".git/worker-guard").exists())
        self.contract.write_text("rework")
        run = Path(self.cli("before", "--root", self.repo, "--contract", self.contract,
                            "--fallback-contract", fallback).stdout.strip())
        self.assertIn("- `app.py`", (run / "rules.md").read_text())
        run = self.start("other.py", "--fallback-contract", fallback)
        self.assertNotIn("app.py", (run / "rules.md").read_text())

    def test_accept_status_second_after_and_pruning(self):
        parent = self.repo / ".git/worker-guard"
        expired = parent / "expired"
        expired.mkdir(parents=True)
        stamp = time.time() - 15 * 86400
        os.utime(expired, (stamp, stamp))
        run = self.start()
        self.assertFalse(expired.exists())
        changed = self.write("other.py", "changed\n")
        self.finish(run, expected=4)
        self.cli("accept", "--run", run, changed, expected=2)
        self.cli("accept", "--run", run, "--reason", " ", changed, expected=2)
        self.cli("accept", "--run", run, "--reason", "planned", self.repo / "unknown", expected=2)
        self.cli("status", "--run", run, expected=4)
        self.cli("accept", "--run", run, "--reason", "planned", changed)
        self.cli("status", "--run", run)
        refused = self.cli("after", "--run", run, expected=2)
        self.assertIn("already ran", refused.stderr)
        entry = json.loads((run / "report.json").read_text())["changes"][0]
        self.assertEqual(entry["resolution"], {"action": "accepted", "reason": "planned"})

    def test_accept_single_path_and_prints_review_templates(self):
        run = self.start()
        paths = [self.write("other.py", "changed\n"), self.write("new.py", "changed\n")]
        result = self.cli("after", "--run", run, expected=4)
        self.assertIn("Read each file's diff first; accept one file at a time with its own reason.", result.stdout)
        accept = [shlex.split(line) for line in result.stdout.splitlines() if " accept --run " in line]
        restore = [shlex.split(line) for line in result.stdout.splitlines() if " restore --run " in line]
        command = [sys.executable, "-B", str(GUARD)]
        self.assertEqual(accept, [[*command, "accept", "--run", str(run), "--reason", "REASON", "--", "PATH"]])
        self.assertEqual(restore, [[*command, "restore", "--run", str(run), "--", "PATH"]])
        self.cli("accept", "--run", run, "--reason", "shared", *paths, expected=2)
        report = json.loads((run / "report.json").read_text())
        self.assertTrue(all("resolution" not in entry for entry in report["changes"]))
        self.cli("accept", "--run", run, "--reason", "first reason", paths[0])
        self.assertIn(str(paths[1]), self.cli("status", "--run", run, expected=4).stdout)
        self.cli("accept", "--run", run, "--reason", "second reason", paths[1])
        report = json.loads((run / "report.json").read_text())
        self.assertEqual([self.paths(report)[str(path)]["resolution"]["reason"] for path in paths],
                         ["first reason", "second reason"])

    def test_clean_status_is_explicit(self):
        run = self.start()
        self.finish(run)
        self.assertEqual(self.cli("status", "--run", run).stdout, "No unresolved findings.\n")

    def test_commit_push_switch_and_fetch(self):
        remote = self.base / "remote.git"
        self.git("init", "-q", "--bare", remote)
        self.git("remote", "add", "origin", remote)
        run = self.start()
        self.write("other.py", "committed by worker\n")
        self.commit()
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-qc", "worker")
        report = self.finish(run, expected=4)
        self.assertEqual(self.kinds(report, "other.py"), {"out-of-scope"})
        names = [entry["path"] for entry in report["git"]]
        for ref in ("HEAD", "current branch", "refs/heads/main", "refs/remotes/origin/main"):
            self.assertTrue(any(f" {ref} " in name for name in names), names)
        self.assertIn("user's approval", self.cli("restore", "--run", run, names[0], expected=2).stderr)
        for name in names:
            self.cli("accept", "--run", run, "--reason", "authorized", name)
        clone = self.base / "clone"
        self.git("clone", "-q", "-b", "main", remote, clone)
        self.git("commit", "-q", "--allow-empty", "-m", "remote update", repo=clone)
        self.git("push", "-q", "origin", "main", repo=clone)
        run = self.start()
        self.git("fetch", "-q", "origin")
        self.finish(run)

    def test_submodule_and_new_worktree(self):
        sub = self.base / "sub"
        self.git("clone", "-q", self.repo, sub)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "中文 lib")
        self.commit()
        run = self.start("中文 lib/app.py")
        self.write("中文 lib/app.py", "submodule change\n")
        report = self.finish(run)
        self.assertEqual(list(self.paths(report)), [str(self.repo / "中文 lib/app.py")])

        (self.repo / "app.py").chmod(0o600)
        run = self.start("app.py")
        tree = self.base / "worktree"
        self.git("worktree", "add", "-q", "--detach", tree)
        (tree / "app.py").write_text("worktree change\n")
        (tree / "app.py").chmod(0o700)
        (tree / ".scratch").mkdir()
        (tree / ".scratch/ignored.txt").touch()
        report = self.finish(run, "--new-worktree", tree)
        self.assertEqual(list(self.paths(report)), [str(tree / "app.py")])
        self.cli("restore", "--run", run, tree / "app.py")
        self.assertEqual((tree / "app.py").read_text(), "x = 1\n")
        self.assertEqual(stat.S_IMODE((tree / "app.py").stat().st_mode), 0o644)

        run = self.start("app.py", "--extra-repo", tree)
        (tree / "app.py").write_text("another edit\n")
        self.git("branch", "shared")
        report = self.finish(run, expected=4)
        self.assertEqual(len(report["changes"]), 1)
        self.assertEqual(len(report["git"]), 1)
        self.assertIn("refs/heads/shared", report["git"][0]["path"])

    def test_removed_submodule_files_can_be_restored(self):
        sub = self.base / "sub"
        self.git("clone", "-q", self.repo, sub)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", sub, "sub")
        self.commit()
        run = self.start("sub/app.py")
        self.git("submodule", "deinit", "-f", "sub")
        report = self.finish(run, expected=4)
        self.assertIn("deleted", self.kinds(report, "sub/app.py"))
        self.cli("restore", "--run", run, self.repo / "sub/app.py")
        self.assertEqual((self.repo / "sub/app.py").read_text(), "x = 1\n")

    def test_repo_without_commits(self):
        self.git("update-ref", "-d", "HEAD")
        run = self.start()
        self.write("app.py", "changed\n")
        self.finish(run)

    def test_parallel_runs(self):
        a = self.start("app.py\nguide.MD", "--label", "first")
        b = self.start("other.py may-delete\nguide.MD", "--label", "second", "--allow-docs")
        self.write("app.py", "owned by first\n")
        (self.repo / "other.py").unlink()
        self.write("guide.MD", "in both scopes\n")
        self.write("third.py", "owned by neither\n")
        for run, foreign, label in ((a, "other.py", "second"), (b, "app.py", "first")):
            report = self.finish(run, expected=4)
            entry = self.paths(report)[str(self.repo / foreign)]
            self.assertEqual(entry["parallel_run"], label)
            self.assertEqual(entry["findings"], [])
            self.assertEqual(self.kinds(report, "third.py"), {"out-of-scope"})
            self.assertEqual(self.kinds(report, "guide.MD"), {"document"} if run == a else set())

    def test_finished_parallel_run_cannot_cover_unrecorded_versions(self):
        self.write("app.py", "original code with enough content to be gutted\n" * 60)
        self.write("mode.py", "original mode test\n")
        self.commit()
        a = self.start("app.py\nmode.py\nunrecorded.py\nshared.py", "--label", "first")
        b = self.start("other.py", "--label", "second")
        c = self.start("shared.py", "--label", "third")
        with (self.repo / "app.py").open("a") as stream:
            stream.write("first worker added a line\n")
        mode = self.write("mode.py", "first worker edited the file\n")
        self.finish(a)
        shared = self.write("shared.py", "third worker created the file\n")
        self.finish(c)
        self.write("app.py", "gutted\n")
        mode.chmod(0o755)
        self.write("unrecorded.py", "new file\n")
        report = self.finish(b, expected=4)
        for name in ("app.py", "mode.py", "unrecorded.py"):
            self.assertIn("out-of-scope", self.kinds(report, name))
            self.assertNotIn("parallel_run", self.paths(report)[str(self.repo / name)])
        self.assertIn("shrunk", self.kinds(report, "app.py"))
        self.assertEqual(self.kinds(report, "shared.py"), set())
        self.assertEqual(self.paths(report)[str(shared)]["parallel_run"], "third")


if __name__ == "__main__":
    unittest.main()
