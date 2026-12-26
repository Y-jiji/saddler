"""Correctness tests for install.sh, with a throwaway home."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Final

INSTALL: Final = Path(__file__).resolve().parent.parent / "install.sh"
BEGIN: Final = "#>>>>>>>>>>>>>># saddler"


class InstallTest(unittest.TestCase):
    """install.sh run as a person would, outside the sandbox."""

    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name)
        self.bashrc = self.home / ".bashrc"

    def install(self, *names: str) -> None:
        """Run install.sh on the named skills, or all, declining to overwrite skills it installed before."""
        subprocess.run(["bash", str(INSTALL), *names], input="n\n" * 20, capture_output=True, text=True, check=True,
                       env={**os.environ, "HOME": str(self.home), "CODEX_SKILLS_DIR": str(self.home / "skills")})

    def testobjects(self) -> None:
        """Each installed module works without its callers."""
        self.install("forkify")
        scripts = self.home / ".codex" / "saddler"
        root = self.home / "project"
        root.mkdir()
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        name = "session-installed"
        state = root / ".git" / "saddler"
        view = state / "view" / name
        record = state / "lock" / "view" / name

        def run(*args: str | Path) -> str:
            result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, timeout=4)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.strip()

        run("git", "init", "-q", "-b", "main")
        run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base", "--allow-empty")
        run(scripts / "forkshell.sh", "human", "--", "true")
        run(scripts / "forkshell.sh", "human", "delete")
        (scripts / "forkshell.sh").unlink()
        run(scripts / "project.sh", "create", root)
        run(scripts / "project.sh", "open", root, name, str(os.getpid()))
        (scripts / "project.sh").unlink()
        policy = self.home / ".codex" / "sandbox" / "whitelist.txt"
        holder = scripts / "holder.sh"
        try:
            run(scripts / "view.sh", "execute", view, record, root, policy, root, "touch", "private")
            (scripts / "view.sh").unlink()
            run(holder, "execute", record, view / "display", root, "test", "-f", "private")
            self.assertFalse((root / "private").exists())
        finally:
            run(holder, "delete", record, view / "display")

    def testdefaults(self) -> None:
        subprocess.run(["bash", str(INSTALL)], env={"HOME": str(self.home)}, capture_output=True, check=True)
        skills = self.home / ".agents" / "skills"
        expected = {"fig", "forkify", "lint", "ui", "autonomous", "deslop", "systheme", "codex-io"}
        self.assertEqual({p.name for p in skills.iterdir()}, expected)
        for name in ("fig", "forkify", "lint", "codex-io"):
            policy = skills / name / "agents" / "openai.yaml"
            self.assertIn("allow_implicit_invocation: false", policy.read_text())
        self.assertTrue((skills / "forkify" / "hooks.json").is_file())
        self.assertTrue((self.home / ".codex" / "AGENTS.md").is_file())

    def testsetup(self) -> None:
        self.install("forkify")
        project = self.home / "work"
        project.mkdir()
        skill = self.home / "skills" / "forkify"
        env = {**os.environ, "HOME": str(self.home)}
        for _ in range(2):
            subprocess.run(["python3", str(skill / "migrate.py"), str(project), "--setup"],
                           env=env, check=True, capture_output=True)
        config = project / ".codex"
        self.assertEqual((config / "config.toml").read_bytes(), (skill / "config.toml").read_bytes())
        self.assertTrue((config / "hooks" / "sessionstartsandbox.py").exists())
        self.assertTrue((self.home / ".codex" / "saddler" / "enter.sh").exists())

    def testbashrc(self) -> None:
        self.bashrc.write_text("before\n")
        self.install()
        with self.bashrc.open("a") as f:
            f.write("after\n")
        self.install()
        text = self.bashrc.read_text()
        self.assertEqual(text.count(BEGIN), 1)
        self.assertIn("before\n", text)
        self.assertIn("after\n", text)
        self.assertIn('forkshell() { "$HOME/.codex/saddler/forkshell.sh" "$@"; }', text)

    def testsymlink(self) -> None:
        target = self.home / "dotfiles" / "bashrc"
        target.parent.mkdir()
        target.write_text("mine\n")
        self.bashrc.symlink_to(target)
        self.install()
        self.assertTrue(self.bashrc.is_symlink())
        self.assertIn("mine\n", target.read_text())
        self.assertIn(BEGIN, target.read_text())

    def testwhitelist(self) -> None:
        box = self.home / ".codex" / "sandbox"
        box.mkdir(parents=True)
        (box / "whitelist.txt").write_text("ro /mine\n")
        self.install("forkify")
        repo = (INSTALL.parent / "forkify" / "whitelist.txt").read_text()
        self.assertEqual((box / "whitelist.txt").read_text(), repo)
        self.assertEqual((box / "whitelist.txt.old").read_text(), "ro /mine\n")
        (box / "whitelist.txt.old").unlink()
        self.install("forkify")
        self.assertFalse((box / "whitelist.txt.old").exists())

    def testnamed(self) -> None:
        skills = self.home / "skills"
        self.install("lint")
        self.assertEqual([path.name for path in skills.iterdir()], ["lint"])
        self.assertFalse((self.home / ".codex" / "saddler").exists())
        self.assertFalse(self.bashrc.exists())
        (skills / "lint" / "SKILL.md").write_text("old\n")
        self.install("lint")
        self.assertNotEqual((skills / "lint" / "SKILL.md").read_text(), "old\n")
        self.install("forkify")
        self.assertTrue((self.home / ".codex" / "saddler" / "sandbox.sh").exists())
        self.assertIn(BEGIN, self.bashrc.read_text())

    def testsys(self) -> None:
        codex = self.home / ".codex"
        codex.mkdir()
        (codex / "AGENTS.md").write_text("mine\n")
        self.install("sys")
        self.assertEqual((codex / "AGENTS.md").read_text(), (INSTALL.parent / "SYSTEM.md").read_text())
        self.assertEqual((codex / "AGENTS.md.old").read_text(), "mine\n")
        self.assertFalse((self.home / "skills").exists())
        (codex / "AGENTS.md").unlink()
        self.install("lint")
        self.assertFalse((codex / "AGENTS.md").exists())

    def testunknown(self) -> None:
        with self.assertRaises(subprocess.CalledProcessError):
            self.install("lint", "nosuch")
        self.assertFalse((self.home / "skills").exists())
        self.assertFalse(self.bashrc.exists())

    def testunrelated(self) -> None:
        names = ("mathguide", "optimize", "evalguide", "codeguide", "fileguard", "production")
        for name in names:
            (self.home / "skills" / name).mkdir(parents=True)
        self.install("lint")
        for name in names:
            self.assertTrue((self.home / "skills" / name).exists())


if __name__ == "__main__":
    unittest.main()
