"""Exercise the installed codex function in an isolated Bash with a recording executable."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Final

INSTALL: Final = Path(__file__).resolve().parent.parent / "workaround" / "codex-io" / "install.sh"


class CodexIoTest(unittest.TestCase):
    """Keep the real Codex home, executable and login files out of each test."""

    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.home = Path(holder.name)
        self.rc = self.home / ".bashrc"
        self.rc.write_text('function codex() { echo old; }\n#>>>>>>>>>>>>>># saddler\n'
                           'forkshell() { echo fork; }\n#<<<<<<<<<<<<<<# saddler\n')
        binary = self.home / "codex"
        binary.write_text('#!/bin/bash\nprintf "%s\\0" "$@"\nexit 19\n')
        binary.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": str(self.home) + os.pathsep + os.environ["PATH"],
                    "XDG_RUNTIME_DIR": str(self.home / "missing")}
        self.install()

    def install(self) -> None:
        """Register the command in this home."""
        subprocess.run(["bash", str(INSTALL)], env=self.env, check=True, capture_output=True)

    def call(self, *args: str) -> list[str]:
        """Return exactly the argument list received by the real executable."""
        done = subprocess.run(["bash", "-c", 'source ~/.bashrc; codex "$@"', "_", *args],
                              capture_output=True, text=True, env=self.env, timeout=3)
        self.assertEqual(done.returncode, 19, done.stderr)
        return done.stdout.split("\0")[:-1]

    def testmarkers(self) -> None:
        first = self.rc.read_text()
        self.install()
        self.assertEqual(self.rc.read_text(), first)
        self.assertIn("function codex() { echo old; }", first)
        self.assertIn("forkshell() { echo fork; }", first)
        self.assertEqual(first.count("#>>>>>>>>>>>>>># saddler codex-io"), 1)
        self.assertTrue((self.home / ".agents/skills/codex-io/SKILL.md").exists())

    def testfallback(self) -> None:
        self.assertEqual(self.call("resume", "--last"), ["resume", "--last"])

    def testprivate(self) -> None:
        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            self.env["XDG_RUNTIME_DIR"] = folder
            args = ["exec", "--", "a b\n'$(touch x)'", ""]
            override = ["-c", f"log_dir='{folder}/codex-logs'"]
            self.assertEqual(self.call(*args), ["--no-daemon", *override, *args])
            self.assertEqual(self.call("--no-daemon", "resume"), [*override, "--no-daemon", "resume"])
            self.assertEqual(self.call("app-server"), ["app-server", "--log-dir", folder + "/codex-logs"])
            for words in (["--remote", "ws://example"], ["-c", "log_dir='/other'"], ["doctor"], ["--version"]):
                self.assertEqual(self.call(*words), words)
            logs = Path(folder) / "codex-logs"
            self.assertEqual(logs.stat().st_mode & 0o777, 0o700)
            logs.chmod(0o755)
            self.assertEqual(self.call("exec", "test"), ["exec", "test"])
            logs.rmdir()
            logs.symlink_to(self.home)
            self.assertEqual(self.call("exec", "test"), ["exec", "test"])

    def testmounts(self) -> None:
        """Replace a catalog atomically and reuse the model cache across commands."""
        (self.home / "codex").write_text("""#!/bin/bash
set -eu
cd "$CODEX_HOME"
for path in models_cache.json cache/{codex_apps_tools,codex_apps_server_info,remote_plugin_catalog} shell_snapshots; do
    [[ $(stat -f -c %T "$path") == tmpfs ]]
done
cat models_cache.json
printf '\\0'
echo warm > models_cache.json
echo catalog > cache/remote_plugin_catalog/tmp
mv cache/remote_plugin_catalog/{tmp,current}
echo snapshot > shell_snapshots/example
echo local > cache/other
echo saved > history.jsonl
exit 19
""")
        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            self.env["XDG_RUNTIME_DIR"] = folder
            for name in ("first home", "second"):
                state = self.home / name
                self.env["CODEX_HOME"] = str(state)
                state.mkdir()
                model = state / "models_cache.json"
                model.write_text(name + "\n")
                self.assertEqual(self.call("resume"), [name + "\n"])
                self.assertEqual(self.call("exec"), ["warm\n"])
                self.assertEqual(model.read_text(), name + "\n")
                self.assertFalse((state / "cache/remote_plugin_catalog/current").exists())
                self.assertFalse((state / "shell_snapshots/example").exists())
                self.assertEqual((state / "cache/other").read_text(), "local\n")
                self.assertEqual((state / "history.jsonl").read_text(), "saved\n")
