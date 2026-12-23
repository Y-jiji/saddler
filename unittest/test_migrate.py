"""Correctness tests for migrate.py, run on throwaway projects."""

import json
import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from typing import Final

REPO: Final = Path(__file__).resolve().parent.parent
FILEGUARD: Final = REPO / "forkify"
MIGRATE: Final = FILEGUARD / "migrate.py"
HOOKS: Final = ("pretoolusewrite.py", "sessionstartsandbox.py")
GUARD: Final = 'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)/.codex/hooks/pretoolusewrite.py" || exit 2'
START: Final = 'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)/.codex/hooks/sessionstartsandbox.py"'
MATCHER: Final = "^(apply_patch|spawn_agent|view_image)$"


def entry(command: str, timeout: int, matcher: str = "") -> dict[str, object]:
    """One hook group as hooks.json holds it."""
    hook = {"type": "command", "command": command, "timeout": timeout}
    return {"matcher": matcher, "hooks": [hook]} if matcher else {"hooks": [hook]}


def currenthooks() -> dict[str, object]:
    """The hook entries of an up to date project."""
    return {"SessionStart": [entry(START, 10)],
            "PreToolUse": [entry(GUARD, 110, MATCHER)]}


class MigrateTest(unittest.TestCase):
    """migrate.py as a command, with a throwaway home."""

    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name)
        self.work = self.home / "work"
        self.work.mkdir()

    def runscript(self, *words: str, root: Path | None = None) -> str:
        """The script's output for one folder."""
        done = subprocess.run(["python3", str(MIGRATE), str(root or self.work), *words], capture_output=True, text=True,
                              check=True, env={**os.environ, "HOME": str(self.home)})
        return done.stdout

    def project(self, name: str, settings: dict[str, object] | None = None) -> Path:
        """A git repository on main with one commit, holding .codex, with hooks.json when given."""
        folder = self.work / name
        (folder / ".codex").mkdir(parents=True)
        if settings is not None:
            (folder / ".codex" / "hooks.json").write_text(json.dumps(settings))
        for words in (("init", "-q", "-b", "main"), ("config", "user.name", "t"), ("config", "user.email", "t@t"),
                      ("add", "-A"), ("commit", "-q", "--allow-empty", "-m", "init")):
            self.git(folder, *words)
        return folder

    def git(self, folder: Path, *words: str) -> str:
        """Run git in a folder and return its output."""
        return subprocess.run(["git", "-C", str(folder), *words], capture_output=True, text=True, check=True).stdout.strip()

    def current(self, name: str) -> Path:
        """A project with the wanted entries and hook files."""
        folder = self.project(name, {"hooks": currenthooks()})
        shutil.copy2(FILEGUARD / "config.toml", folder / ".codex")
        (folder / ".codex" / "hooks").mkdir()
        for hook in HOOKS:
            shutil.copy2(FILEGUARD / hook, folder / ".codex" / "hooks" / hook)
        return folder

    def testscan(self) -> None:
        one = self.current("one")
        deep = self.project("a/b/deep", {"hooks": {"Stop": [entry(GUARD, 5)]}})
        output = self.runscript()
        self.assertNotIn(str(one), output)
        self.assertIn(str(deep), output)

    def testskip(self) -> None:
        old = {"hooks": {"Stop": [entry(GUARD, 5)]}}
        for name in ("target/x", "node_modules/x", ".hidden/x"):
            self.project(name, old)
        (self.home / ".codex").mkdir()
        (self.home / ".codex" / "hooks.json").write_text(json.dumps(old))
        self.git(self.home, "init", "-q")
        self.assertIn("no project under", self.runscript(root=self.home))

    def testcurrent(self) -> None:
        folder = self.current("one")
        path = folder / ".codex" / "hooks.json"
        text = json.dumps({"hooks": currenthooks()}, indent=7)
        path.write_text(text)
        self.assertIn("no project under", self.runscript("--apply"))
        self.assertEqual(path.read_text(), text)

    def testhookbytes(self) -> None:
        folder = self.current("one")
        path = folder / ".codex" / "hooks.json"
        text = path.read_text()
        (folder / ".codex" / "hooks" / "pretoolusewrite.py").write_text("stale\n")
        self.runscript("--apply")
        self.assertEqual((folder / ".codex" / "hooks" / "pretoolusewrite.py").read_bytes(),
                         (FILEGUARD / "pretoolusewrite.py").read_bytes())
        self.assertEqual(path.read_text(), text)

    def testentries(self) -> None:
        hooks = currenthooks()
        hooks["SessionEnd"] = [entry(GUARD, 5)]
        hooks["PreToolUse"] = [entry(GUARD, 110, "Bash")]
        hooks["Stop"] = [entry("echo mine", 3)]
        folder = self.current("one")
        (folder / ".codex" / "hooks.json").write_text(json.dumps({"hooks": hooks}))
        self.runscript("--apply")
        wanted = {**currenthooks(), "Stop": [entry("echo mine", 3)]}
        self.assertEqual(json.loads((folder / ".codex" / "hooks.json").read_text())["hooks"], wanted)

    def testsharedgroup(self) -> None:
        group = entry(GUARD, 5)
        group["hooks"].append({"type": "command", "command": "echo mine", "timeout": 3})
        folder = self.project("one", {"hooks": {"PreToolUse": [group]}})
        self.runscript("--apply")
        hooks = json.loads((folder / ".codex" / "hooks.json").read_text())["hooks"]
        self.assertEqual(hooks["PreToolUse"], [entry("echo mine", 3), entry(GUARD, 110, MATCHER)])
        self.assertIn("no project under", self.runscript())

    def testconfig(self) -> None:
        folder = self.current("one")
        path = folder / ".codex" / "config.toml"
        path.write_text('[shell_environment_policy.set] # mine\nSADDLER_BUILD = "make"\n[tui]\n')
        self.runscript("--apply")
        policy = tomllib.loads(path.read_text())["shell_environment_policy"]["set"]
        self.assertEqual(policy["SADDLER_BUILD"], "make")
        self.assertIn("enter.sh", policy["BASH_ENV"])
        self.assertIn("no project under", self.runscript())

    def testconflict(self) -> None:
        folder = self.current("one")
        path = folder / ".codex" / "config.toml"
        text = 'shell_environment_policy.set.BASH_ENV = "/mine"\n'
        path.write_text(text)
        self.assertIn("already set", self.runscript("--apply"))
        self.assertEqual(path.read_text(), text)

    def testunused(self) -> None:
        folder = self.project("one", {"hooks": {"Stop": [entry("echo mine", 3)]}})
        text = (folder / ".codex" / "hooks.json").read_text()
        self.assertIn("no project under", self.runscript("--apply"))
        self.assertEqual((folder / ".codex" / "hooks.json").read_text(), text)
        self.assertFalse((folder / ".codex" / "hooks").exists())

    def testowncopy(self) -> None:
        folder = self.project("clone", {"hooks": {"SessionEnd": [entry("python3 forkify/pretoolusewrite.py", 110)]}})
        text = (folder / ".codex" / "hooks.json").read_text()
        (folder / "forkify").mkdir()
        (folder / "forkify" / "migrate.py").write_text("older\n")
        output = self.runscript("--apply")
        self.assertIn("pull it", output)
        self.assertEqual((folder / "forkify" / "migrate.py").read_text(), "older\n")
        self.assertEqual((folder / ".codex" / "hooks.json").read_text(), text)

    def testinstalled(self) -> None:
        saddler = self.home / ".codex" / "saddler"
        saddler.mkdir(parents=True)
        (saddler / "sandbox.sh").write_text("older\n")
        output = self.runscript("--apply")
        self.assertIn("sandbox.sh differs", output)
        self.assertEqual((saddler / "sandbox.sh").read_text(), "older\n")

    def testunreadable(self) -> None:
        folder = self.project("one")
        (folder / ".codex" / "hooks.json").write_text("{not json")
        self.assertIn("cannot read", self.runscript("--apply"))
        self.assertEqual((folder / ".codex" / "hooks.json").read_text(), "{not json")

    def testnested(self) -> None:
        one = self.current("one")
        old = {"hooks": {"Stop": [entry(GUARD, 5)]}}
        (one / "sub" / ".codex").mkdir(parents=True)
        (one / "sub" / ".codex" / "hooks.json").write_text(json.dumps(old))
        self.assertIn("no project under", self.runscript("--apply"))
        self.assertEqual(json.loads((one / "sub" / ".codex" / "hooks.json").read_text()), old)

    def testplain(self) -> None:
        plain = self.work / "plain" / ".codex"
        plain.mkdir(parents=True)
        (plain / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [entry(GUARD, 5)]}}))
        self.assertIn("no project under", self.runscript("--apply"))

    def testcommit(self) -> None:
        folder = self.current("one")
        (folder / ".codex" / "hooks" / "pretoolusewrite.py").write_text("stale\n")
        (folder / "a.txt").write_text("one\n")
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-qm", "hooks")
        (folder / "a.txt").write_text("two\n")
        self.runscript("--apply")
        self.assertEqual(self.git(folder, "log", "-1", "--format=%s"), "chore(.codex): update forkify hooks")
        self.assertEqual(self.git(folder, "status", "--porcelain"), "M a.txt")

    def testbranch(self) -> None:
        folder = self.current("one")
        (folder / ".codex" / "hooks" / "pretoolusewrite.py").write_text("stale\n")
        self.git(folder, "checkout", "-qb", "work")
        head = self.git(folder, "rev-parse", "HEAD")
        self.assertIn("uncommitted", self.runscript("--apply"))
        self.assertEqual(self.git(folder, "rev-parse", "HEAD"), head)

    def testdryrun(self) -> None:
        folder = self.current("one")
        (folder / ".codex" / "hooks" / "pretoolusewrite.py").write_text("stale\n")
        output = self.runscript()
        self.assertIn("copy pretoolusewrite.py", output)
        self.assertIn("dry run", output)
        self.assertEqual((folder / ".codex" / "hooks" / "pretoolusewrite.py").read_text(), "stale\n")


if __name__ == "__main__":
    unittest.main()
