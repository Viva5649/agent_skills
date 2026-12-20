#!/usr/bin/env python3
"""sync-rules 行为测试。用临时目录模拟工作 clone、项目仓库和家目录，不碰真实文件。

运行：python3 scripts/test_sync_rules.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "sync-rules.py"
sys.dont_write_bytecode = True

GIT_ENV = dict(
    os.environ,
    GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.com",
    GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.com",
    GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
)

RULES_AGENTS = """# AGENTS.md

<!-- shared:preamble -->
Always respond in Chinese
<!-- /shared -->

## 沟通

<!-- shared:communication -->
- 通用沟通 v1
<!-- /shared -->
- 只在全局的条目

## Coding Rules

Read [Coding Rules](./coding-rules.md).
"""

PROJECT_AGENTS = """# 项目协作规则

<!-- shared:preamble -->
<!-- /shared -->

## 沟通

<!-- shared:communication -->
- 旧的沟通
<!-- /shared -->
- 只在项目的条目
"""

GEMINI = """# GEMINI.md

开头说明。

## Work Efficiently

batch.

## 派发给执行者

- 主控 agent

### 执行者：Codex
"""

CODING = "## Coding Rules\n\n1. Think.\n"
P_CODING = "系统规则/强制规则/强制规则_编程指导思想.md"
P_DISPATCH = ".claude/rules/dispatch-workers.md"


def git(args, cwd):
    subprocess.run(["git"] + args, cwd=str(cwd), env=GIT_ENV, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def commit_all(repo):
    git(["add", "."], repo)
    git(["commit", "-q", "-m", "snapshot"], repo)


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="sync-rules-test-"))
        self.home = self.root / "home"
        self.home.mkdir()
        self.work = self.root / "agent_skills"
        (self.work / "scripts").mkdir(parents=True)
        shutil.copy(str(SRC), str(self.work / "scripts" / "sync-rules.py"))
        self.rules = self.work / "rules"
        self.rules.mkdir()
        (self.rules / "AGENTS.md").write_text(RULES_AGENTS)
        (self.rules / "GEMINI.md").write_text(GEMINI)
        (self.rules / "coding-rules.md").write_text(CODING)
        git(["init", "-q", "-b", "main"], self.work)
        commit_all(self.work)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "AGENTS.md").write_text(PROJECT_AGENTS)
        git(["init", "-q", "-b", "main"], self.project)
        commit_all(self.project)

    def tearDown(self):
        shutil.rmtree(str(self.root), ignore_errors=True)

    def run_cmd(self, *args):
        env = dict(GIT_ENV, HOME=str(self.home))
        proc = subprocess.run([sys.executable, str(self.work / "scripts" / "sync-rules.py")] + list(args),
                              cwd=str(self.root), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True)
        return proc.returncode, proc.stdout

    def ok(self, *args):
        rc, out = self.run_cmd(*args)
        self.assertEqual(rc, 0, out)
        return out

    def p(self, rel):
        return self.project / rel


class ProjectTest(Base):
    def test_set_project_validates(self):
        rc, out = self.run_cmd("set-project", str(self.root / "missing"))
        self.assertNotEqual(rc, 0)
        plain = self.root / "plain"
        plain.mkdir()
        (plain / "AGENTS.md").write_text(PROJECT_AGENTS)
        rc, out = self.run_cmd("set-project", str(plain))
        self.assertIn("not the root of a git repository", out)
        self.p("AGENTS.md").write_text("# 无共享块\n")
        rc, out = self.run_cmd("set-project", str(self.project))
        self.assertIn("has no shared blocks", out)

    def test_to_project_then_check_clean(self):
        self.ok("set-project", str(self.project))
        self.ok("to-project")
        agents = self.p("AGENTS.md").read_text()
        self.assertIn("<!-- shared:preamble -->\nAlways respond in Chinese\n<!-- /shared -->", agents)
        self.assertIn("- 通用沟通 v1", agents)
        self.assertIn("- 只在项目的条目", agents)
        self.assertNotIn("只在全局的条目", agents)
        self.assertNotIn("旧的沟通", agents)
        self.assertEqual(self.p("GEMINI.md").read_text(), GEMINI)
        self.assertEqual(self.p(P_CODING).read_text(), "# 强制规则_编程指导思想\n\n" + CODING)
        dispatch = self.p(P_DISPATCH).read_text()
        self.assertTrue(dispatch.startswith("<!-- 由 agent_skills"))
        self.assertIn("## 派发给执行者\n\n- 主控 agent", dispatch)
        self.assertNotIn("Work Efficiently", dispatch)
        out = self.ok("check")
        self.assertIn("Rules are in sync", out)
        out = self.ok("to-project", "--force")
        self.assertIn("Already in sync", out)

    def test_to_repo_writes_back_blocks_and_files(self):
        self.ok("set-project", str(self.project))
        self.ok("to-project")
        commit_all(self.project)
        agents = self.p("AGENTS.md").read_text().replace("- 通用沟通 v1", "- 通用沟通 v2")
        self.p("AGENTS.md").write_text(agents)
        self.p("GEMINI.md").write_text(GEMINI.replace("- 主控 agent", "- 主控 agent v2"))
        self.p(P_CODING).write_text("# 强制规则_编程指导思想\n\n## Coding Rules\n\n1. Think more.")
        rc, out = self.run_cmd("check")
        self.assertEqual(rc, 1)
        self.assertIn("shared block communication differs", out)
        self.assertIn("is out of date", out)
        self.ok("to-repo")
        rules_agents = (self.rules / "AGENTS.md").read_text()
        self.assertIn("- 通用沟通 v2", rules_agents)
        self.assertIn("- 只在全局的条目", rules_agents)
        self.assertNotIn("只在项目的条目", rules_agents)
        self.assertIn("v2", (self.rules / "GEMINI.md").read_text())
        self.assertEqual((self.rules / "coding-rules.md").read_text(), "## Coding Rules\n\n1. Think more.")
        self.assertIn("- 主控 agent v2", self.p(P_DISPATCH).read_text())
        self.assertIn("Rules are in sync", self.ok("check"))

    def test_uncommitted_target_blocks_write(self):
        self.ok("set-project", str(self.project))
        self.ok("to-project")
        commit_all(self.project)
        self.p("GEMINI.md").write_text("我的未提交改动\n")
        (self.rules / "GEMINI.md").write_text(GEMINI + "\n新增\n")
        rc, out = self.run_cmd("to-project")
        self.assertEqual(rc, 1)
        self.assertIn("has uncommitted changes", out)
        self.assertEqual(self.p("GEMINI.md").read_text(), "我的未提交改动\n")
        self.ok("to-project", "--force")
        self.assertIn("新增", self.p("GEMINI.md").read_text())

    def test_block_name_mismatch_is_an_error(self):
        self.ok("set-project", str(self.project))
        self.p("AGENTS.md").write_text(PROJECT_AGENTS.replace("shared:preamble", "shared:other"))
        rc, out = self.run_cmd("to-project", "--force")
        self.assertEqual(rc, 1)
        self.assertIn("missing in", out)

    def test_project_flag_overrides_record(self):
        rc, out = self.run_cmd("to-project")
        self.assertIn("no project registered", out)
        self.ok("to-project", "--project", str(self.project))
        self.assertTrue(self.p(P_DISPATCH).is_file())


class InstallTest(Base):
    def links(self):
        h = self.home
        out = {}
        for d in (h / ".agents", h / ".codex", h / ".gemini" / "config", h / ".qoder"):
            out[d / "AGENTS.md"] = self.rules / "AGENTS.md"
            out[d / "coding-rules.md"] = self.rules / "coding-rules.md"
        out[h / ".gemini" / "config" / "GEMINI.md"] = self.rules / "GEMINI.md"
        return out

    def test_install_links_all_nine(self):
        self.ok("install")
        links = self.links()
        self.assertEqual(len(links), 9)
        for link, target in links.items():
            self.assertEqual(os.readlink(str(link)), str(target.resolve()))
        self.assertIn("Rules are in sync", self.ok("check"))

    def test_existing_files(self):
        same = self.home / ".codex" / "AGENTS.md"
        same.parent.mkdir(parents=True)
        same.write_text(RULES_AGENTS)
        other = self.home / ".qoder" / "coding-rules.md"
        other.parent.mkdir(parents=True)
        other.write_text("我自己的版本\n")
        rc, out = self.run_cmd("install")
        self.assertEqual(rc, 1)
        self.assertTrue(same.is_symlink())
        self.assertFalse(other.is_symlink())
        self.assertEqual(other.read_text(), "我自己的版本\n")
        self.assertIn("exists with different content", out)

    def test_after_sync_states(self):
        out = self.ok("after-sync")
        self.assertIn("python3", out)
        self.assertIn("install --skip", out)

        self.ok("install", "--skip")
        self.assertEqual(self.ok("after-sync").strip(), "")

        self.ok("install")
        removed = self.home / ".agents" / "AGENTS.md"
        removed.unlink()
        out = self.ok("after-sync")
        self.assertIn("Linked", out)
        self.assertTrue(removed.is_symlink())

    def test_after_sync_with_project(self):
        self.ok("set-project", str(self.project))
        out = self.ok("after-sync")
        self.assertNotIn("install --skip", out)
        self.assertIn("Rules differ", out)
        self.ok("to-project")
        self.assertEqual(self.ok("after-sync").strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
