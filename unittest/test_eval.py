"""Codex exec transcripts and verdicts, without a live model."""

import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import eval as runner


class EvalTest(unittest.TestCase):
    """One recorded conversation and its judge."""

    def testresume(self) -> None:
        prompts = []

        def execute(cmd, *, cwd, input, **options):
            prompts.append(input)
            self.assertEqual(cmd[:2], ["codex", "exec"])
            if "--output-schema" in cmd:
                self.assertIn("read-only", cmd)
                self.assertIn("file_change", input)
                self.assertIn("Done", input)
                result = Path(cmd[cmd.index("--output-last-message") + 1])
                result.write_text(json.dumps({"pass": True, "reason": "one file"}))
                return subprocess.CompletedProcess(cmd, 0)
            self.assertTrue((cwd / "AGENTS.md").exists())
            if "resume" in cmd:
                self.assertEqual(cmd[-2:], ["thread-1", "-"])
                (cwd / "x").write_text("updated")
                events = [{"type": "item.completed", "item": {"type": "file_change"}},
                          {"type": "item.completed", "item": {"type": "agent_message", "text": "Done"}}]
            else:
                events = [{"type": "thread.started", "thread_id": "thread-1"}]
            return subprocess.CompletedProcess(cmd, 0, "\n".join(map(json.dumps, events)))

        case = {"turns": ["Change x", "example", "sanction"], "changed": ["x"]}
        with mock.patch.object(subprocess, "run", side_effect=execute):
            result = runner.run(case, {}, runner.ROOT / "SYSTEM.md", None, None)
        self.assertEqual(result, (True, "one file"))
        self.assertEqual(prompts[:2], ["Change x", "sanction"])

    def testfailed(self) -> None:
        failed = json.dumps({"type": "turn.failed", "error": {"message": "offline"}})
        with mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, failed)):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                runner.send("test", Path.cwd(), None, None)
