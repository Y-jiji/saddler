"""Correctness tests for the forkify hooks and sandbox.sh."""

import fcntl
import json
import os
import tomllib
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from typing import Final

REPO: Final = Path(__file__).resolve().parent.parent
FILEGUARD: Final = REPO / "forkify"
HOOK: Final = FILEGUARD / "pretoolusewrite.py"
SCRIPTS: Final = (
    "enter.sh", "sandbox.sh", "whitelist.sh",
    "holder.sh", "view.sh", "project.sh", "requestcheckpoint.sh", "forkshell.sh",
)
STARTUP: Final = tomllib.loads((FILEGUARD / "config.toml").read_text())["shell_environment_policy"]["set"]
WHITELIST: Final = "ro /usr\nro /etc\n"


def git(root: Path, *words: str) -> str:
    """Run git in a project and return its output."""
    return subprocess.run(["git", "-C", str(root), *words], capture_output=True, text=True, check=True).stdout.strip()


class SandboxCase(unittest.TestCase):
    """A throwaway home with the scripts installed, and a project with one session folder."""

    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name)
        self.saddler = self.home / ".codex" / "saddler"
        self.saddler.mkdir(parents=True)
        for name in SCRIPTS:
            shutil.copy2(FILEGUARD / name, self.saddler / name)
            (self.saddler / name).chmod(0o755)
        self.box = self.home / ".codex" / "sandbox"
        self.box.mkdir()
        (self.box / "whitelist.txt").write_text(WHITELIST)
        (self.home / "tmp").mkdir()
        (self.home / "hidden").write_text("hidden\n")
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh" / "config").write_text("real\n")
        self.root = self.home / "my proj"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.name", "t")
        git(self.root, "config", "user.email", "t@t")
        (self.root / ".codex").mkdir()
        (self.root / ".codex" / "hooks.json").write_text("{}\n")
        (self.root / ".gitignore").write_text("target/\n")
        (self.root / "a.txt").write_text("one\n")
        (self.root / "del.txt").write_text("gone\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "old")
        (self.root / "a.txt").write_text("two\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        self.base = git(self.root, "rev-parse", "HEAD")
        (self.root / "target").mkdir()
        (self.root / "target" / "art").write_text("art\n")
        self.state = self.root / ".git" / "saddler"
        self.lock = self.state / "lock"
        self.processes: list[subprocess.Popen[bytes]] = []
        self.first = self.newcodex()
        self.session("s-1")
        self.addCleanup(self.stopall)

    def newcodex(self) -> subprocess.Popen[bytes]:
        """A process standing in for one running Codex."""
        codex = subprocess.Popen(["sleep", "300"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        self.processes.append(codex)
        return codex

    def session(self, name: str) -> Path:
        """The folder the session hook makes."""
        folder = self.state / ("session-" + name)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def environ(self, session: str, codex: subprocess.Popen[bytes]) -> dict[str, str]:
        """The environment Codex would give a shell."""
        return {**os.environ, "HOME": str(self.home), "TMPDIR": str(self.home / "tmp"),
                "CODEX_THREAD_ID": session, "CODEX_SESSION_ID": session, "CODEX_PID": str(codex.pid)}

    def shell(self, command: str, session: str = "s-1", codex: subprocess.Popen[bytes] | None = None,
              cwd: Path | None = None, agent: str | None = None) -> subprocess.CompletedProcess[str]:
        """Start a Codex shell in the given thread."""
        env = {**self.environ(session, codex or self.first), **STARTUP, "CODEX_THREAD_ID": agent or session}
        return subprocess.run(["bash", "-c", command],
                              capture_output=True, text=True, env=env, cwd=cwd or self.root, timeout=60)

    def holder(self, name: str) -> int:
        """The holder PID in a view's registration."""
        return int((self.lock / "view" / name).read_text().split()[0])

    def stopall(self) -> None:
        """End every stand-in Codex and every holder."""
        for codex in self.processes:
            codex.kill()
            codex.wait()
        for path in (self.lock / "view").glob("*") if (self.lock / "view").is_dir() else []:
            word = path.read_text().split()[0]
            if word.isdigit():
                try:
                    os.kill(int(word), signal.SIGKILL)
                except OSError:
                    pass
        time.sleep(0.05)


class HookTest(SandboxCase):
    """pretoolusewrite.py and sessionstartsandbox.py on hook payloads."""

    def runhook(self, payload: dict[str, object], codex: subprocess.Popen[bytes] | None = None) -> dict[str, object]:
        """The hook's parsed output, empty when it prints nothing."""
        done = subprocess.run(["python3", str(HOOK)], input=json.dumps({"session_id": "s-1", **payload}),
                              capture_output=True, text=True, check=True, cwd=self.root,
                              env=self.environ("s-1", codex or self.first), timeout=60)
        return json.loads(done.stdout) if done.stdout else {}

    def testbash(self) -> None:
        call = {"tool_name": "Bash", "tool_input": {"command": "touch made"}}
        self.assertEqual(self.runhook(call)["hookSpecificOutput"]["permissionDecision"], "deny")
        shutil.copy2(FILEGUARD / "config.toml", self.root / ".codex")
        self.assertEqual(self.runhook(call), {})

    def testrefused(self) -> None:
        link = self.home / "tmp" / "link"
        link.symlink_to(self.root / "a.txt")
        for tool in ("apply_patch", "view_image"):
            output = self.runhook({"tool_name": tool, "tool_input": {"path": str(link)}})
            self.assertEqual(output["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.runhook({"tool_name": "view_image", "tool_input": {"path": "/tmp/image"}}), {})
        git(self.root, "checkout", "-q", "--orphan", "empty")
        self.assertEqual(self.runhook({"tool_name": "apply_patch"}), {})

    def testrecord(self) -> None:
        self.runhook({"session_id": "s-9", "tool_name": "spawn_agent"})
        self.assertTrue((self.state / "session-s-9").is_dir())
        subprocess.run(["python3", str(FILEGUARD / "sessionstartsandbox.py")], check=True, text=True,
                       cwd=self.root, input=json.dumps({"session_id": "s-8"}), env=self.environ("s-8", self.first))
        self.assertTrue((self.state / "session-s-8").is_dir())

    def testspawn(self) -> None:
        spawn = {"tool_name": "spawn_agent", "tool_input": {}}
        self.assertEqual(self.runhook(spawn), {})
        self.assertEqual(self.runhook({**spawn, "session_id": "s-2"}, self.newcodex()), {})
        git(self.root, "checkout", "-q", "--orphan", "empty")
        output = self.runhook(spawn)
        self.assertIn("not a git repository", output["hookSpecificOutput"]["permissionDecisionReason"])


class ShellTest(SandboxCase):
    """sandbox.sh on invocations shaped like Codex's."""

    def testbang(self) -> None:
        env = {**self.environ("s-1", self.first), **STARTUP}
        done = subprocess.run(["bash", "-lc", "echo 'a b' > made\nbash -c 'cat made'; exit 17"],
                              cwd=self.root, env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual((done.returncode, done.stdout), (17, "a b\n"), done.stderr)
        self.assertEqual(self.shell("cat made").stdout, "a b\n")
        self.assertFalse((self.root / "made").exists())

    def testmissingstartup(self) -> None:
        (self.saddler / "enter.sh").unlink()
        done = self.shell("touch escaped")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((self.root / "escaped").exists())

    def testmissingthread(self) -> None:
        env = {**self.environ("s-1", self.first), **STARTUP}
        del env["CODEX_THREAD_ID"]
        done = subprocess.run(["bash", "-c", "touch escaped"], cwd=self.root, env=env, capture_output=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((self.root / "escaped").exists())

    def testconfined(self) -> None:
        done = self.shell("echo made > made; cat '%s/hidden'; cat target/art" % self.home)
        self.assertIn("No such file", done.stderr)
        self.assertEqual(done.stdout, "art\n")
        self.assertFalse((self.root / "made").exists())
        self.assertEqual(self.shell("cat made").stdout, "made\n")

    def testoverlay(self) -> None:
        self.shell("echo changed > a.txt", agent="a1")
        self.assertEqual((self.root / "a.txt").read_text(), "two\n")
        self.assertEqual(self.shell("cat a.txt", agent="a1").stdout, "changed\n")
        self.assertEqual(self.shell("cat a.txt", agent="a2").stdout, "two\n")
        self.assertEqual(self.shell("cat a.txt").stdout, "two\n")

    def testlayout(self) -> None:
        self.shell("true", agent="a1")
        agent = self.state / "view" / "session-a1"
        self.assertEqual({p.name for p in agent.iterdir()}, {"fork", "work", "git", "display"})
        self.assertEqual({p.name for p in self.state.iterdir()}, {"lock", "session-s-1", "view"})
        self.assertEqual(str((self.root / ".git" / "alt").readlink()), ".")
        self.assertEqual((self.lock / "view" / "session-a1").read_text().split()[1:3], ["0", "session-a1"])
        self.assertEqual(git(self.root, "rev-parse", "session-a1"), self.base)
        self.assertEqual((self.lock / "base").read_text().strip(), self.base)
        self.assertEqual(git(self.root, "config", "gc.pruneExpire"), "never")

    def testcommit(self) -> None:
        done = self.shell("echo mine > a.txt; git commit -qam mine; git log -1 --format=%s")
        self.assertEqual(done.stdout, "mine\n", done.stderr)
        self.assertEqual((self.root / "a.txt").read_text(), "two\n")
        self.assertEqual(git(self.root, "show", "session-s-1:a.txt"), "mine")
        self.assertEqual(git(self.root, "rev-parse", "main"), self.base)

    def testotherfork(self) -> None:
        self.shell("echo mine > a.txt; git commit -qam mine")
        self.session("s-2")
        done = self.shell("cat a.txt; git log -1 --format=%s saddler/session-s-1", "s-2", self.newcodex())
        self.assertEqual(done.stdout, "two\nmine\n", done.stderr)

    def testguard(self) -> None:
        self.assertIn("Read-only", self.shell("echo x >> .codex/hooks.json").stderr)
        done = self.shell("git update-ref refs/remotes/saddler/main HEAD || echo refused; git config saddler.x y && echo set")
        self.assertEqual(done.stdout.split(), ["refused", "set"], done.stderr)
        self.assertEqual(git(self.root, "config", "--default", "", "saddler.x"), "")

    def testnocommit(self) -> None:
        git(self.root, "checkout", "-q", "--orphan", "empty")
        self.shell("echo x > nc.txt")
        self.assertEqual((self.root / "nc.txt").read_text(), "x\n")

    def testdirty(self) -> None:
        (self.root / "a.txt").write_text("dirty\n")
        done = self.shell("echo ran")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("uncommitted changes", done.stderr)

    def testbusy(self) -> None:
        self.shell("true")
        (self.lock / "checkpointing").touch()
        with open(self.lock / "checkpoint", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            done = self.shell("echo ran")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("checkpoint is running", done.stderr)
        self.assertEqual(self.shell("echo ran").stdout, "ran\n")

    def testnofolder(self) -> None:
        shutil.rmtree(self.state / "session-s-1")
        done = self.shell("echo ran")
        self.assertEqual(done.stdout, "")
        self.assertIn("no session folder", done.stderr)

    def testoutside(self) -> None:
        done = self.shell("echo ran", cwd=self.home)
        self.assertEqual(done.stdout, "")
        self.assertIn("no session folder", done.stderr)

    def testplainfolder(self) -> None:
        plain = self.home / "plain"
        (plain / ".git" / "saddler" / "session-s-1").mkdir(parents=True)
        done = self.shell("echo x > made.txt; echo ran", cwd=plain)
        self.assertEqual(done.stdout, "ran\n", done.stderr)
        self.assertEqual((plain / "made.txt").read_text(), "x\n")

if __name__ == "__main__":
    unittest.main()
