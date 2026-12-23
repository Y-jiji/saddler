#!/usr/bin/env python3
"""Check log and cache placement and thread resume in a private, disposable Codex home."""

import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import Final

WRAPPER: Final = Path(__file__).resolve().with_name("codex-io.sh")
MARK: Final = "codex-io-resume-check"


CHECK: Final = """set -eu
cd "$CODEX_HOME"
for path in models_cache.json cache/codex_apps_tools cache/codex_apps_server_info cache/remote_plugin_catalog shell_snapshots; do
    test "$(stat -f -c %T "$path")" = tmpfs
done
touch cache/remote_plugin_catalog/check shell_snapshots/check
printf %s """ + MARK


def server(home: Path, runtime: Path, thread: str = "") -> str:
    """Create a thread with a local command or read that thread back after restart."""
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "CODEX_HOME": str(home / ".codex"),
           "XDG_RUNTIME_DIR": str(runtime), "OPENAI_BASE_URL": "http://127.0.0.1:1/v1"}
    # The isolated, offline home has no login. Keep startup warnings out of test output.
    proc = subprocess.Popen([str(WRAPPER), "app-server"], cwd=home, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    def request(method: str, **params: object) -> dict:
        """Send one JSON-RPC request at a time, skipping asynchronous events."""
        print(json.dumps({"method": method, "params": params, "id": 1}), file=proc.stdin, flush=True)
        for line in proc.stdout:
            message = json.loads(line)
            if message.get("id") == 1:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message["result"]
        raise RuntimeError("Codex closed its output")

    try:
        request("initialize", clientInfo={"name": "codex-io", "version": "1"}, capabilities={"experimentalApi": True})
        print('{"method":"initialized"}', file=proc.stdin, flush=True)
        if thread:
            result = request("thread/resume", threadId=thread)["thread"]
            if result["id"] != thread or not any(
                item.get("aggregatedOutput") == MARK for turn in result["turns"] for item in turn["items"]
            ):
                raise RuntimeError("the saved command was missing after resume")
            return thread
        thread = request("thread/start", cwd=str(home), ephemeral=False)["thread"]["id"]
        request("thread/shellCommand", threadId=thread, command=CHECK, timeoutMs=2000)
        for line in proc.stdout:
            event = json.loads(line)
            item = event.get("params", {}).get("item", {})
            if event.get("method") == "item/completed" and item.get("type") == "commandExecution":
                if item.get("aggregatedOutput") != MARK or item.get("exitCode") != 0:
                    raise RuntimeError(f"cache check failed: {item}")
                return thread
        raise RuntimeError("the test command did not complete")
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def main() -> None:
    """Discard the test logs and caches and verify the saved history is independent."""
    parent = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory(dir=parent) as ram:
        home, runtime = Path(temp), Path(ram)
        state, logs = home / ".codex", runtime / "codex-logs"
        state.mkdir()
        thread = server(home, runtime)
        if not any(logs.glob("logs_*.sqlite")) or any(state.glob("logs_*.sqlite")):
            raise RuntimeError("Codex did not isolate the logs database")
        if not any(state.glob("state_*.sqlite")) or not any((state / "sessions").rglob(f"*{thread}*.jsonl")):
            raise RuntimeError("no durable Codex state or rollout in the test home")
        cache, = runtime.glob("codex-cache-*")
        for path in ("cache/remote_plugin_catalog/check", "shell_snapshots/check"):
            if not (cache / path).exists() or (state / path).exists():
                raise RuntimeError(f"unexpected location for {path}")
        shutil.rmtree(cache)
        shutil.rmtree(logs)
        server(home, runtime, thread)
        print("PASS: Codex resumed the saved thread after its temporary logs and caches were removed.")


if __name__ == "__main__":
    def timeout(signum: int, frame: object) -> None:
        """Bound the wait for app-server events."""
        raise TimeoutError("Codex persistence check timed out")

    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(15)
    main()
