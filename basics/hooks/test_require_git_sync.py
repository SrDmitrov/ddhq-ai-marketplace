"""Tests for require_git_sync.py.

Run from this directory: python3 -m unittest test_require_git_sync -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from require_git_sync import check, creates_branch

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "require_git_sync.py")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"]


def run(*args, cwd):
    subprocess.run(GIT + list(args), cwd=cwd, check=True, capture_output=True)


class TestCreatesBranch(unittest.TestCase):
    def test_forms(self):
        cases = [
            ("switch", ["-c", "x"], (True, None)),
            ("switch", ["-c", "x", "develop"], (True, "develop")),
            ("checkout", ["-b", "x", "origin/develop"], (True, "origin/develop")),
            ("branch", ["x"], (True, None)),
            ("branch", ["x", "develop"], (True, "develop")),
            ("branch", ["--track", "x", "origin/main"], (True, "origin/main")),
            ("branch", ["--track=direct", "-f", "x", "main"], (True, "main")),
            ("branch", ["-c", "x"], (True, None)),
            ("branch", ["-C", "old", "x"], (True, "old")),
            ("branch", ["--create-reflog", "x"], (True, None)),
            ("branch", ["-fq", "x", "main"], (True, "main")),
            ("branch", ["-fc", "old", "x"], (True, "old")),
            ("branch", ["-mf", "a", "b"], (False, None)),
            ("branch", ["--", "x"], (True, None)),
            ("branch", ["-f", "--", "x", "main"], (True, "main")),
            ("switch", ["develop"], (False, None)),
            ("checkout", ["main"], (False, None)),
            ("branch", ["--list"], (False, None)),
            ("branch", ["-m", "a", "b"], (False, None)),
            ("branch", ["-d", "x"], (False, None)),
            ("branch", ["-u", "origin/main", "x"], (False, None)),
        ]
        for subcmd, args, want in cases:
            with self.subTest(subcmd=subcmd, args=args):
                self.assertEqual(creates_branch(subcmd, args), want)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class TestRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        origin = os.path.join(self.tmp, "origin.git")
        seed = os.path.join(self.tmp, "seed")
        self.repo = os.path.join(self.tmp, "repo")
        run("init", "-q", "--bare", origin, cwd=self.tmp)
        run("clone", "-q", origin, seed, cwd=self.tmp)
        run("commit", "-q", "--allow-empty", "-m", "one", cwd=seed)
        run("push", "-q", "origin", "HEAD:main", cwd=seed)
        run("clone", "-q", origin, self.repo, cwd=self.tmp)
        self.seed = seed

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fetch_head_age(self, seconds):
        path = os.path.join(self.repo, ".git", "FETCH_HEAD")
        open(path, "a").close()
        t = os.path.getmtime(path) - seconds
        os.utime(path, (t, t))

    def test_fresh_and_up_to_date_passes(self):
        run("fetch", "-q", cwd=self.repo)
        self.assertIsNone(check("git commit -m x", cwd=self.repo))
        self.assertIsNone(check("git switch -c feature", cwd=self.repo))

    def test_no_fetch_blocks(self):
        path = os.path.join(self.repo, ".git", "FETCH_HEAD")
        if os.path.exists(path):
            os.remove(path)
        self.assertIn("no `git fetch`", check("git commit -m x", cwd=self.repo)[0])

    def test_stale_fetch_blocks(self):
        self.fetch_head_age(16 * 60)
        self.assertIn("no `git fetch`", check("git checkout -b feature", cwd=self.repo)[0])

    def test_behind_blocks_until_pulled(self):
        run("commit", "-q", "--allow-empty", "-m", "two", cwd=self.seed)
        run("push", "-q", "origin", "HEAD:main", cwd=self.seed)
        run("fetch", "-q", cwd=self.repo)
        self.assertIn("main is 1 commit(s) behind origin/main", check("git commit -m x", cwd=self.repo)[0])
        self.assertIn("behind", check("git branch feature main", cwd=self.repo)[0])
        self.assertIsNone(check("git branch feature origin/main", cwd=self.repo))
        run("pull", "-q", "--ff-only", cwd=self.repo)
        self.assertIsNone(check("git commit -m x", cwd=self.repo))

    def test_sync_in_same_command_passes(self):
        self.fetch_head_age(16 * 60)
        self.assertIsNone(check("git fetch && git pull --ff-only && git commit -m x", cwd=self.repo))
        self.assertIsNotNone(check("git commit -m x && git fetch", cwd=self.repo))
        self.assertIsNone(check("git fetch &&\ngit commit -m x", cwd=self.repo))

    def test_sync_counts_only_when_chained_by_and(self):
        self.fetch_head_age(16 * 60)
        for sep in ("; ", " || ", " | ", " & ", "\n"):
            self.assertIn("no `git fetch`", check("git fetch%sgit commit -m x" % sep, cwd=self.repo)[0], sep)
        self.assertIsNotNone(check("git fetch && git status; git commit -m x", cwd=self.repo))

    def test_fetch_in_same_command_still_checks_behind(self):
        run("commit", "-q", "--allow-empty", "-m", "two", cwd=self.seed)
        run("push", "-q", "origin", "HEAD:main", cwd=self.seed)
        run("fetch", "-q", cwd=self.repo)
        self.assertIn("behind", check("git fetch && git commit -m x", cwd=self.repo)[0])
        self.assertIsNone(check("git fetch && git pull --ff-only && git commit -m x", cwd=self.repo))
        # A pull syncs the current branch only, not another start point.
        run("branch", "-q", "other", cwd=self.repo)
        run("branch", "-q", "--set-upstream-to=origin/main", "other", cwd=self.repo)
        self.assertIn("behind", check("git pull && git branch feature other", cwd=self.repo)[0])

    def test_switch_in_same_command_moves_checked_branch(self):
        run("commit", "-q", "--allow-empty", "-m", "two", cwd=self.seed)
        run("push", "-q", "origin", "HEAD:main", cwd=self.seed)
        run("fetch", "-q", cwd=self.repo)
        run("branch", "-q", "other", cwd=self.repo)
        run("branch", "-q", "--set-upstream-to=origin/main", "other", cwd=self.repo)
        run("pull", "-q", "--ff-only", cwd=self.repo)  # main up to date, other 1 behind
        for switch in ("git switch other", "git checkout other"):
            with self.subTest(switch=switch):
                self.assertIn("other is 1", check("git fetch && %s && git commit -m x" % switch, cwd=self.repo)[0])
                self.assertIn("other is 1", check("git pull && %s && git commit -m x" % switch, cwd=self.repo)[0])
                self.assertIsNone(check("%s && git pull && git commit -m x" % switch, cwd=self.repo))
        self.assertIsNone(check("git checkout other -- f && git commit -m x", cwd=self.repo))
        self.assertIsNone(check("git switch other && git switch main && git commit -m x", cwd=self.repo))

    def test_sync_of_another_repo_does_not_count(self):
        self.fetch_head_age(16 * 60)
        self.assertIsNotNone(check("git -C %s fetch && git commit -m x" % self.seed, cwd=self.repo))
        self.assertIsNone(check("git -C %s fetch && git commit -m x" % self.repo, cwd=self.tmp))
        other_git_dir = os.path.join(self.seed, ".git")
        self.assertIsNotNone(check("git --git-dir %s fetch && git commit -m x" % other_git_dir, cwd=self.repo))
        self.assertIsNotNone(check("git --git-dir=%s fetch && git commit -m x" % other_git_dir, cwd=self.repo))
        self.assertIsNone(check("git --git-dir .git fetch && git commit -m x", cwd=self.repo))

    def test_other_commands_and_no_origin_pass(self):
        self.fetch_head_age(16 * 60)
        self.assertIsNone(check("git status && git switch main", cwd=self.repo))
        run("remote", "remove", "origin", cwd=self.repo)
        self.assertIsNone(check("git commit -m x", cwd=self.repo))

    def test_hook_exit_code_and_message(self):
        self.fetch_head_age(16 * 60)
        data = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}, "cwd": self.repo})
        r = subprocess.run([sys.executable, HOOK], input=data, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Blocked (rule: git-sync): git commit -m x", r.stderr)
        self.assertIn("git pull --ff-only", r.stderr)


if __name__ == "__main__":
    unittest.main()
