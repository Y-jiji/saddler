"""Correctness tests for forkshell.sh, run as a person would in a terminal."""

import fcntl
import os
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_fileguard import SandboxCase, git


class ForkShellTest(SandboxCase):
    """forkshell.sh from the project folder, with the throwaway home."""

    def forkshell(self, name: str, *words: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        """Run forkshell.sh on the view of branch name, with the given words and input."""
        environ = {name: value for name, value in os.environ.items()
                   if name not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_AGENT", "CLAUDE_PROJECT_DIR", "CLAUDE_PID",
                                   "SADDLER_VIEW")}
        environ.update({"HOME": str(self.home), "TMPDIR": str(self.home / "tmp"), "TERM": "dumb"})
        return subprocess.run([str(self.saddler / "forkshell.sh"), name, *words], input=stdin, capture_output=True,
                              text=True, env=environ, cwd=self.root, timeout=60)

    def branch(self) -> str:
        """The branch of the person's view human-h1."""
        return "human-h1"

    def testcommand(self) -> None:
        done = self.forkshell("human-h1", "--", "bash", "-c", "echo mine > a.txt && git commit -qam 'mine too'")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.root / "a.txt").read_text(), "two\n")
        self.assertEqual(git(self.root, "show", self.branch() + ":a.txt"), "mine")

    def testinteractive(self) -> None:
        done = self.forkshell("human-h1", stdin="echo inside $SADDLER_VIEW\ncat a.txt\nexit\n")
        self.assertIn("inside human-h1\ntwo\n", done.stdout, done.stderr)
        self.assertIn("(fork human-h1)", done.stderr)
        done = self.forkshell("human-h1", "--", stdin="echo bare\nexit\n")
        self.assertIn("bare\n", done.stdout, done.stderr)

    def testreuse(self) -> None:
        self.forkshell("human-h1", "--", "bash", "-c", "echo kept > k.txt")
        self.assertEqual(self.forkshell("human-h1", "--", "cat", "k.txt").stdout, "kept\n")
        self.assertFalse((self.root / "k.txt").exists())

    def testwritable(self) -> None:
        done = self.forkshell("human-h1", "--", "bash", "-c",
                              "echo x > .claude/x && echo y >> ~/.ssh/config && cat ~/hidden")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "hidden\n")
        self.assertFalse((self.root / ".claude" / "x").exists())
        self.assertEqual((self.home / ".ssh" / "config").read_text(), "real\ny\n")

    def testbadname(self) -> None:
        done = self.forkshell("bad name", "--", "true")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("usage", done.stderr)
        done = self.forkshell("human-h1", "true")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("usage", done.stderr)

    def testagent(self) -> None:
        self.shell("echo agent > w.txt")
        done = self.forkshell("session-s-1", "--", "bash", "-c", "cat w.txt && echo person > p.txt")
        self.assertEqual(done.stdout, "agent\n", done.stderr)
        self.assertEqual(self.shell("cat p.txt").stdout, "person\n")

    def testsubagent(self) -> None:
        done = self.forkshell("session-s-1-agent-a1", "--", "git", "branch", "--show-current")
        self.assertEqual(done.stdout, "session-s-1-agent-a1\n", done.stderr)

    def testdefault(self) -> None:
        done = self.forkshell("main", "--", "true")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("default branch", done.stderr)

    def testexisting(self) -> None:
        git(self.root, "branch", "feature-x", "main~1")
        done = self.forkshell("feature-x", "--", "bash", "-c", "git branch --show-current && cat a.txt")
        self.assertEqual(done.stdout, "feature-x\none\n", done.stderr)

    def testdelete(self) -> None:
        """A delete removes the branch, the view and its registration; the next view of NAME starts from the base."""
        self.forkshell("human-h1", "--", "bash", "-c",
                       "echo k > k.txt && git add k.txt && git commit -qm k && echo u > u.txt")
        done = self.forkshell("human-h1", "delete")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(git(self.root, "branch", "--list", "human-h1"), "")
        self.assertFalse((self.state / "view" / "human-h1").exists())
        self.assertFalse((self.lock / "view" / "human-h1").exists())
        done = self.forkshell("human-h1", "--", "bash", "-c", "git log -1 --format=%s && cat k.txt u.txt")
        self.assertEqual(done.stdout, "base\n", done.stderr)

    def testdeleterunning(self) -> None:
        """A delete ends a command running in the view, which does not bring the branch back, while a command in
        another view finishes."""
        self.forkshell("human-h1", "--", "true")
        self.forkshell("human-h2", "--", "true")
        started = self.state / "view" / "human-h1" / "fork" / "started"
        with ThreadPoolExecutor() as pool:
            late = pool.submit(self.forkshell, "human-h1", "--", "bash", "-c",
                               "git commit -q --allow-empty -m late && touch started && sleep 30")
            other = pool.submit(self.forkshell, "human-h2", "--", "bash", "-c", "sleep 2 && echo ok")
            for _ in range(500):
                if started.exists():
                    break
                time.sleep(0.02)
            done = self.forkshell("human-h1", "delete")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("preempted", late.result().stderr)
        self.assertEqual(other.result().stdout, "ok\n", other.result().stderr)
        self.assertEqual(git(self.root, "branch", "--list", "human-h1"), "")

    def testdeletebusy(self) -> None:
        """A delete while the checkpoint lock is held is refused and keeps the branch."""
        self.forkshell("human-h1", "--", "true")
        with open(self.lock / "checkpoint", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            done = self.forkshell("human-h1", "delete")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("run this again shortly", done.stderr)
        self.assertNotEqual(git(self.root, "branch", "--list", "human-h1"), "")


if __name__ == "__main__":
    unittest.main()
