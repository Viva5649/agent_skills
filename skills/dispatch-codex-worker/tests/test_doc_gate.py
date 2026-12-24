#!/usr/bin/env python3
"""Change guard integration tests for run-codex.sh, using a fake codex binary."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent.parent / "scripts" / "run-codex.sh"
FAKE_CODEX = """#!/usr/bin/env bash
cat > "$CODEX_ARTIFACTS_DIR/prompt.txt"
echo done > "$CODEX_TASK_DIR/summary.md"
eval "$FAKE_ACTION"
"""


CONTRACT = "TASK BODY\n\n```change-scope\napp.py\nREADME.md\n```\n"


class DocGateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo = root / "repo"
        self.bin = root / "bin"
        self.sessions = root / "sessions"
        for d in (self.repo, self.bin, self.sessions):
            d.mkdir()
        codex = self.bin / "codex"
        codex.write_text(FAKE_CODEX)
        codex.chmod(0o755)
        self.git("init", "-q")
        (self.repo / "README.md").write_text("base\n")
        (self.repo / "dirty.md").write_text("base\n")
        (self.repo / "app.py").write_text("x = 1\n")
        self.git("add", ".")
        self.commit("base")
        # Uncommitted user edits that exist before dispatch
        (self.repo / "dirty.md").write_text("user edit\n")
        (self.repo / "中文 笔记.md").write_text("user note\n")
        self.task = self.repo / ".scratch" / "_adhoc" / "codex" / "t1"
        self.task.mkdir(parents=True)
        (self.task / "task.md").write_text(CONTRACT)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)

    def commit(self, msg):
        self.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", msg)

    def dispatch(self, action, *flags):
        env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                   FAKE_ACTION=action, CODEX_SESSIONS_DIR=str(self.sessions))
        env.pop("CODEX_DRY_RUN", None)
        return subprocess.run(["bash", str(LAUNCHER), "--work-dir", str(self.repo), "--task-id", "t1", *flags],
                              env=env, capture_output=True, text=True)

    def assert_blocked(self, action, name):
        r = self.dispatch(action)
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn(f"{self.repo / name}\n", r.stdout)
        self.assertIn("document:", r.stdout)

    def prompt(self):
        return (self.task / "artifacts" / "prompt.txt").read_text()

    def test_code_edits_pass_and_rule_is_appended(self):
        r = self.dispatch("echo 'x = 2' > app.py; echo r > .scratch/report.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.prompt().startswith("TASK BODY\n"))
        self.assertIn("Change Limits", self.prompt())
        self.assertIn("Docs To Update", self.prompt())
        self.assertEqual((self.task / "task.md").read_text(), CONTRACT)

    def test_modify_create_delete_are_blocked(self):
        for action, name in (("echo x >> README.md", "README.md"),
                             ("mkdir -p web && echo x > web/Index.HTML", "web/Index.HTML"),
                             ("rm README.md", "README.md")):
            with self.subTest(action=action):
                self.assert_blocked(action, name)
                self.git("checkout", "--", "README.md")

    def test_changes_to_users_uncommitted_files_are_blocked(self):
        self.assert_blocked("echo x >> dirty.md", "dirty.md")
        self.assert_blocked("git checkout -q -- dirty.md", "dirty.md")
        self.assert_blocked("echo x >> '中文 笔记.md'", "中文 笔记.md")

    def test_committed_edit_is_blocked(self):
        self.assert_blocked(
            "echo x >> README.md; git -c user.name=t -c user.email=t@example.com commit -qm x README.md", "README.md")

    def test_codex_failure_keeps_its_exit_code(self):
        r = self.dispatch("echo x >> README.md; exit 7")
        self.assertEqual(r.returncode, 7)
        self.assertIn("README.md", r.stdout)

    def test_allow_doc_edits_keeps_scope_check(self):
        r = self.dispatch("echo x >> README.md", "--allow-doc-edits")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Change Limits", self.prompt())
        self.assertNotIn("Docs To Update", self.prompt())
        r = self.dispatch("echo x > extra.md", "--allow-doc-edits")
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("out-of-scope:", r.stdout)

    def test_read_only_skips_guard(self):
        r = self.dispatch("echo x >> README.md", "--sandbox", "read-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.prompt(), CONTRACT)
        self.assertFalse((self.repo / ".git/worker-guard").exists())

    def test_missing_scope_stops_dispatch(self):
        (self.task / "task.md").write_text("TASK BODY\n")
        r = self.dispatch("exit 7")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("change-scope", r.stderr)
        self.assertFalse((self.task / "artifacts/prompt.txt").exists())

    def test_unplanned_code_deletion(self):
        r = self.dispatch("rm app.py")
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("deleted:", r.stdout)

    def test_rework_inherits_scope(self):
        (self.task / "rework-1.md").write_text("REWORK\n")
        r = self.dispatch("echo y >> app.py", "--rework", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.prompt().startswith("REWORK\n"))
        self.assertIn("- `app.py`", self.prompt())

    def test_dry_run_creates_nothing(self):
        (self.task / "task.md").write_text("TASK BODY\n")
        env = dict(os.environ, CODEX_DRY_RUN="1", CODEX_SESSIONS_DIR=str(self.sessions))
        r = subprocess.run(["bash", str(LAUNCHER), "--work-dir", str(self.repo), "--task-id", "t1"],
                           env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.task / "artifacts").exists())
        self.assertFalse((self.repo / ".git/worker-guard").exists())
        self.assertNotIn(".scratch/", (self.repo / ".git/info/exclude").read_text())

    def test_guard_failure_after_worker_is_visible(self):
        r = self.dispatch("rm -r .git/worker-guard")
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("Change guard failed", r.stderr)

    def test_skip_git_check_warns_and_dispatches_outside_git(self):
        workspace = self.repo.parent / "outside"
        task = workspace / ".scratch/_adhoc/codex/t1"
        task.mkdir(parents=True)
        (task / "task.md").write_text("TASK BODY\n")
        r = self.dispatch("echo hi > app.py", "--work-dir", str(workspace), "--skip-git-check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("changes cannot be checked", r.stderr)
        self.assertTrue((workspace / "app.py").is_file())

    def test_submodule_edit_is_blocked(self):
        lib = self.repo.parent / "lib"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(lib)], check=True, capture_output=True)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "sub")
        self.assert_blocked("echo x >> sub/README.md", "sub/README.md")

    def test_repo_without_commits(self):
        self.git("update-ref", "-d", "HEAD")
        self.assertEqual(self.dispatch("echo 'x = 2' > app.py").returncode, 0)
        self.assert_blocked("echo x >> README.md", "README.md")


if __name__ == "__main__":
    unittest.main()
