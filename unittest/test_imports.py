"""Run lint's startup hook as a separate process in a temporary project."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Final

SCRIPT: Final = Path(__file__).resolve().parents[1] / "lint/imports.py"


class ImportTest(unittest.TestCase):
    """Read the context returned to Codex."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        self.root.mkdir()
        self.home = self.root.parent / "home"
        self.home.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def context(self, text: str) -> dict:
        """Start a session below the root."""
        (self.root / "AGENTS.md").write_text(text)
        folder = self.root / "sub"
        folder.mkdir(exist_ok=True)
        result = subprocess.run(["python3", str(SCRIPT)], input=json.dumps({"cwd": str(folder)}),
                                env={**os.environ, "CODEX_HOME": str(self.home)}, cwd=folder,
                                capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    def testrelative(self) -> None:
        (self.home / "AGENTS.md").write_text("@global.md")
        (self.home / "global.md").write_text("FIRST")
        sub = self.root / "sub"
        sub.mkdir()
        (sub / "AGENTS.md").write_text("@missing.md")
        (sub / "AGENTS.override.md").write_text("@./local.md")
        (sub / "local.md").write_text("LAST")
        result = self.context("Example\n```\n@ignore.md\n```")
        self.assertNotIn("systemMessage", result)
        hook = result["hookSpecificOutput"]
        self.assertEqual(hook["hookEventName"], "SessionStart")
        self.assertLess(hook["additionalContext"].index("FIRST"), hook["additionalContext"].index("LAST"))

    def testrecursive(self) -> None:
        (self.root / "dir").mkdir()
        (self.root / "dir/a.md").write_text("BEFORE\n@../b.md\nAFTER")
        (self.root / "b.md").write_text("MIDDLE")
        text = self.context("@dir/a.md")["hookSpecificOutput"]["additionalContext"]
        self.assertLess(text.index("BEFORE"), text.index("MIDDLE"))
        self.assertLess(text.index("MIDDLE"), text.index("AFTER"))

    def testcycle(self) -> None:
        (self.root / "a.md").write_text("ONCE\n@AGENTS.md")
        text = self.context("@a.md")["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(text.count("ONCE"), 1)

    def testduplicate(self) -> None:
        (self.root / "a.md").write_text("ONCE")
        text = self.context("@a.md\n@./a.md")["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(text.count("ONCE"), 1)

    def testmissing(self) -> None:
        self.assertIn("missing.md", self.context("@missing.md")["systemMessage"])

    def testescape(self) -> None:
        private = self.home / "private.md"
        private.write_text("PRIVATE")
        (self.root / "link.md").symlink_to(private)
        result = self.context("@link.md\n@../home/private.md")
        self.assertIn("systemMessage", result)
        self.assertNotIn("PRIVATE", str(result))

    def testsetup(self) -> None:
        config = self.root / ".codex"
        config.mkdir()
        path = config / "hooks.json"
        other = {"hooks": [{"type": "command", "command": "echo mine"}]}
        path.write_text(json.dumps({"hooks": {"SessionStart": [other]}}))
        for _ in range(2):
            subprocess.run(["python3", str(SCRIPT.with_name("setup.py")), str(self.root)], check=True,
                           capture_output=True)
        first, lint = json.loads(path.read_text())["hooks"]["SessionStart"]
        self.assertEqual(first, other)
        (self.root / "AGENTS.md").write_text("@rules.md")
        (self.root / "rules.md").write_text("CHECK")
        result = subprocess.run(["sh", "-c", lint["hooks"][0]["command"]], input="{}", cwd=self.root,
                                env={**os.environ, "CODEX_HOME": str(self.home)}, check=True,
                                capture_output=True, text=True)
        self.assertIn("CHECK", json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"])
