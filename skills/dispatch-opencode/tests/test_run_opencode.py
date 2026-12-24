#!/usr/bin/env python3
"""Tests for run_opencode.py with a fake opencode2. No network, no model calls."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent.parent / "scripts" / "run_opencode.py"

# Runs $FAKE_1 on the first call, $FAKE_2 on the second, and records each call.
FAKE = r'''#!/usr/bin/env python3
import json, os, subprocess, sys
base = os.environ["FAKE_DIR"]
n = len([f for f in os.listdir(base) if f.startswith("call-")]) + 1
json.dump({"argv": sys.argv[1:], "stdin": sys.stdin.read(), "cwd": os.getcwd(),
           "rules": os.environ.get("OPENCODE_CONFIG_CONTENT")}, open(f"{base}/call-{n}", "w"))
def emit(kind, **kw): print(json.dumps({"type": kind, "sessionID": "ses_fake", **kw}), flush=True)
def text(t, m="m1"): emit("text", part={"type": "text", "messageID": m, "text": t})
def sh(c): subprocess.run(c, shell=True, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
exec(os.environ.get(f"FAKE_{n}", "text('done')"))
'''

QUOTA = "emit('error', error={'type': 'provider.quota', 'message': 'insufficient_quota'}); sys.exit(1)"


class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.repo, self.calls, bin_dir = base / "repo", base / "calls", base / "bin"
        for d in (self.repo, self.calls, bin_dir):
            d.mkdir()
        (bin_dir / "opencode2").write_text(FAKE)
        (bin_dir / "opencode2").chmod(0o755)
        self.env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", FAKE_DIR=str(self.calls),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.git("init", "-q", "-b", "main")
        (self.repo / "README.md").write_text("# r\n")
        (self.repo / "app.py").write_text("x = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.task = self.repo / ".scratch/_adhoc/opencode/t1"
        self.task.mkdir(parents=True)
        (self.task / "task.md").write_text("# Do it\n\n```change-scope\napp.py\nREADME.md\n```\n")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, env=self.env,
                              capture_output=True, text=True).stdout

    def dispatch(self, *flags, fake=(), work_dir=None):
        env = dict(self.env, **{f"FAKE_{i}": code for i, code in enumerate(fake, 1)})
        return subprocess.run([sys.executable, str(LAUNCHER), "--work-dir", str(work_dir or self.repo), "--task-id", "t1", *flags],
                              env=env, capture_output=True, text=True)

    def call(self, n):
        return json.loads((self.calls / f"call-{n}").read_text())

    def info(self):
        return json.loads((self.task / "run.json").read_text())

    def test_success(self):
        run = self.dispatch(fake=["text('thinking', 'm0'); sh('echo y >> app.py'); text('final')"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.task / "summary.md").read_text(), "final\n")
        call = self.call(1)
        self.assertIn("--standalone", call["argv"])
        self.assertIn("alibaba-token-plan-cn/deepseek-v4.1-flash-1214#max", call["argv"])
        self.assertTrue(call["stdin"].startswith("# Do it"))
        self.assertIn("Launcher Rules", call["stdin"])
        self.assertIn("Change Limits", call["stdin"])
        self.assertIn({"action": "shell", "resource": "git *", "effect": "deny"}, json.loads(call["rules"])["permissions"])
        self.assertNotIn(".scratch", self.git("status", "--short"))

    def test_quota_falls_back_in_same_session(self):
        run = self.dispatch(fake=[QUOTA, "text('done')"])
        self.assertEqual(run.returncode, 0, run.stderr)
        argv = self.call(2)["argv"]
        self.assertIn("alibaba-cn/deepseek-v4.1-flash-1214#max", argv)
        self.assertEqual(argv[argv.index("--session") + 1], "ses_fake")
        self.assertIn("ran out of quota", self.call(2)["stdin"])
        self.assertTrue(self.info()["fallback_used"])
        self.assertIn("fallback provider", run.stdout)

    def test_retryable_plan_quota_message_falls_back(self):
        hang = ("emit('retry', error={'type': 'provider.rate-limit', 'message': 'Allocated quota exceeded'});"
                "import time; time.sleep(60)")
        start = time.monotonic()
        self.assertEqual(self.dispatch(fake=[hang, "text('done')"]).returncode, 0)
        self.assertLess(time.monotonic() - start, 20)
        self.assertTrue(self.info()["fallback_used"])

    def test_rate_limit_does_not_fall_back(self):
        for i, message in enumerate(("Requests rate limit exceeded", "concurrency allocated quota exceeded")):
            with self.subTest(message):
                fake = f"emit('retry', error={{'type': 'provider.rate-limit', 'message': '{message}'}}); text('done')"
                (self.task / "run.json").unlink(missing_ok=True)
                env = {f"FAKE_{i + 1}": fake}
                self.env.update(env)
                self.assertEqual(self.dispatch().returncode, 0)
                self.assertFalse(self.info()["fallback_used"])

    def test_quota_everywhere(self):
        self.assertEqual(self.dispatch(fake=[QUOTA, QUOTA]).returncode, 3)

    def test_user_model_has_no_fallback(self):
        self.assertEqual(self.dispatch("--model", "a/b#max", fake=[QUOTA]).returncode, 3)
        self.assertFalse((self.calls / "call-2").exists())

    def test_other_errors_do_not_fall_back(self):
        run = self.dispatch(fake=["emit('error', error={'type': 'provider.auth', 'message': 'bad key'}); sys.exit(1)"])
        self.assertEqual(run.returncode, 1)
        self.assertIn("bad key", run.stderr)
        self.assertFalse((self.calls / "call-2").exists())

    def test_time_limit_stops_children(self):
        marker = self.calls / "late"
        fake = f"sh('rm app.py; sleep 6; touch {marker}')"
        run = self.dispatch("--timeout-min", "0.03", fake=[fake])
        self.assertEqual(run.returncode, 5, run.stderr)
        self.assertIn("deleted:", run.stdout)
        self.assertEqual(self.info()["guard_exit"], 4)
        self.assertTrue((Path(self.info()["guard_run"]) / "report.json").is_file())
        time.sleep(5)
        self.assertFalse(marker.exists())

    def test_commit_detected(self):
        run = self.dispatch(fake=["sh('git commit -q --allow-empty -m x'); text('done')"])
        self.assertEqual(run.returncode, 4)
        self.assertIn("refs/heads/main", run.stdout)

    def test_push_detected(self):
        remote = self.calls.parent / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        self.git("remote", "add", "origin", str(remote))
        run = self.dispatch(fake=["sh('git push -q origin main'); text('done')"])
        self.assertEqual(run.returncode, 4)
        self.assertIn("refs/remotes/origin/main", run.stdout)

    def test_doc_edits_detected(self):
        for i, command in enumerate(("echo x >> README.md", "rm README.md", "echo x > new.HTML", "mkdir d; echo x > d/中文.md"), 1):
            with self.subTest(command):
                self.env[f"FAKE_{i}"] = f"sh({command!r}); text('done')"
                self.assertEqual(self.dispatch().returncode, 4)
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-fdq")

    def test_existing_doc_changes_and_drafts_pass(self):
        (self.repo / "README.md").write_text("# user edit\n")
        fake = "sh('echo x > .scratch/_adhoc/opencode/t1/artifacts/a.md'); text('done')"
        self.assertEqual(self.dispatch(fake=[fake]).returncode, 0)

    def test_allow_doc_edits(self):
        self.assertEqual(self.dispatch("--allow-doc-edits", fake=["sh('echo x >> README.md'); text('done')"]).returncode, 0)
        rules = json.loads(self.call(1)["rules"])["permissions"]
        self.assertFalse([r for r in rules if r["action"] == "edit" and r["effect"] == "deny"])
        self.assertTrue([r for r in rules if r["action"] == "shell" and r["effect"] == "deny"])

    def test_rework_keeps_session_and_access(self):
        self.assertEqual(self.dispatch("--access", "strict").returncode, 0)
        (self.task / "rework-1.md").write_text("fix it")
        run = self.dispatch("--rework", "1", fake=["", "text('fixed')"])
        self.assertEqual(run.returncode, 0, run.stderr)
        call = self.call(2)
        self.assertIn("ses_fake", call["argv"])
        self.assertIn({"action": "shell", "resource": "*", "effect": "deny"}, json.loads(call["rules"])["permissions"])
        self.assertEqual((self.task / "summary.md").read_text(), "done\n")
        self.assertEqual((self.task / "rework-1-summary.md").read_text(), "fixed\n")

    def test_worktree(self):
        wt = self.calls.parent / "wt" / "_adhoc-t1"
        make = (f"sh('git worktree add -q --detach {wt}'); print('\\x1b[90mworktree {wt}\\x1b[0m', file=sys.stderr);"
                f"sh('mkdir -p {wt}/.scratch/_adhoc/opencode/t1/artifacts; echo log > {wt}/.scratch/_adhoc/opencode/t1/artifacts/a.log');")
        self.assertEqual(self.dispatch("--worktree", fake=[make + "text('done')"]).returncode, 0)
        self.assertIn("--worktree=_adhoc-t1", self.call(1)["argv"])
        self.assertEqual(self.info()["worktree"], str(wt))
        self.assertTrue((self.task / "artifacts/a.log").is_file())
        (self.task / "rework-1.md").write_text("fix it")
        run = self.dispatch("--rework", "1", fake=["", "sh('echo x >> README.md; git commit -qam x'); text('done')"])
        self.assertEqual(self.call(2)["cwd"], str(wt))
        self.assertEqual(run.returncode, 4)
        self.assertIn("HEAD", run.stdout)
        self.assertIn(str(wt / "README.md"), run.stdout)

    def test_submodule_uses_host_scratch(self):
        sub = self.calls.parent / "sub"
        self.git("clone", "-q", str(self.repo), str(sub))
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(sub), "lib")
        self.git("commit", "-qm", "sub")
        run = self.dispatch(fake=["sh('echo x >> lib/README.md'); text('done')"], work_dir=self.repo / "lib")
        self.assertEqual(run.returncode, 4, run.stderr)
        self.assertEqual(self.call(1)["cwd"], str(self.repo))
        self.assertIn("lib/README.md", run.stdout)

    def test_repo_without_commits(self):
        self.git("update-ref", "-d", "HEAD")
        self.assertEqual(self.dispatch().returncode, 0)

    def test_missing_scope_stops_dispatch_but_dry_run_passes(self):
        (self.task / "task.md").write_text("# Do it\n")
        self.assertEqual(self.dispatch("--dry-run").returncode, 0)
        run = self.dispatch()
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("change-scope", run.stderr)
        self.assertFalse((self.calls / "call-1").exists())
        self.assertFalse((self.repo / ".git/worker-guard").exists())

    def test_guard_failure_after_worker_is_visible(self):
        run = self.dispatch(fake=["sh('rm -r .git/worker-guard'); text('done')"])
        self.assertEqual(run.returncode, 4, run.stderr)
        self.assertIn("Change guard failed", run.stderr)
        self.assertEqual(self.info()["guard_exit"], 2)

    def test_unplanned_code_deletion(self):
        run = self.dispatch(fake=["sh('rm app.py'); text('done')"])
        self.assertEqual(run.returncode, 4, run.stderr)
        self.assertIn("deleted:", run.stdout)

    def test_rework_inherits_scope(self):
        self.assertEqual(self.dispatch().returncode, 0)
        (self.task / "rework-1.md").write_text("fix it")
        run = self.dispatch("--rework", "1", fake=["", "sh('echo y >> app.py'); text('done')"])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("- `app.py`", self.call(2)["stdin"])

    def test_signal_runs_guard(self):
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(signum=signum):
                marker = self.calls / f"ready-{signum}"
                env = dict(self.env, **{f"FAKE_{len(list(self.calls.glob('call-*'))) + 1}":
                                        f"sh('rm app.py; touch {marker}; sleep 60')"})
                with subprocess.Popen([sys.executable, str(LAUNCHER), "--work-dir", str(self.repo), "--task-id", "t1"],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
                    try:
                        deadline = time.monotonic() + 5
                        while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                            time.sleep(0.01)
                        self.assertTrue(marker.exists())
                        proc.send_signal(signum)
                        stdout, stderr = proc.communicate(timeout=10)
                        self.assertEqual(proc.returncode, 128 + signum, stderr)
                        self.assertIn("deleted:", stdout)
                        self.assertEqual(self.info()["guard_exit"], 4)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                self.git("restore", "app.py")

    def test_bad_arguments(self):
        self.assertEqual(self.dispatch("--feature", "../x").returncode, 2)
        self.assertEqual(self.dispatch("--rework", "1").returncode, 2)
        self.assertEqual(self.dispatch(work_dir=self.calls).returncode, 2)
        (self.task / "task.md").write_text(" \n")
        self.assertEqual(self.dispatch().returncode, 2)


if __name__ == "__main__":
    unittest.main()
