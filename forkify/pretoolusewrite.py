#!/usr/bin/env python3
"""PreToolUse hook. Refuse direct project access outside the thread view."""

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path


def record(payload: dict) -> Path:
    """Mark this session at the project root, including on resume."""
    session = payload["session_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", session):
        raise ValueError("invalid session id")
    cwd = Path(payload.get("cwd") or os.getcwd())
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True)
    root = Path(top.stdout.strip()) if not top.returncode else cwd.resolve()
    (root / ".git" / "saddler" / ("session-" + session)).mkdir(parents=True, exist_ok=True)
    return root


def denial(reason: str) -> dict:
    """Refuse the call and tell Codex why."""
    return {"permissionDecision": "deny", "permissionDecisionReason": reason}


def guard(payload: dict) -> dict:
    """Return the decision for one Codex tool call."""
    tool = payload["tool_name"]
    args = payload.get("tool_input") or {}
    root = record(payload)
    if tool == "Bash":
        # Saddler's own hooks run from the checkout, even before project setup.
        config = root / ".codex" / "config.toml"
        template = Path(__file__).with_name("config.toml")
        if config.is_file() and template.is_file():
            policy = tomllib.loads(config.read_text()).get("shell_environment_policy", {})
            expected = tomllib.loads(template.read_text())["shell_environment_policy"]["set"]
            if policy.get("set", {}).get("BASH_ENV") == expected["BASH_ENV"]:
                return {}
        return denial("Run python3 forkify/migrate.py . --setup in a terminal and restart Codex.")
    head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=root, capture_output=True)
    if head.returncode:
        if tool == "spawn_agent":
            return denial("%s is not a git repository with a commit. Subagents start from the last commit." % root)
        return {}
    if tool == "view_image":
        path = Path(payload.get("cwd") or os.getcwd()) / args["path"]
        if not path.resolve().is_relative_to(root):
            return {}
        return denial("Copy the image from your view to /tmp first.")
    if tool == "apply_patch":
        return denial("apply_patch would edit the real project. Use shell commands in your view.")
    return {}


def main() -> None:
    """Handle one PreToolUse call."""
    payload = json.load(sys.stdin)
    if payload.get("hook_event_name", "PreToolUse") != "PreToolUse":
        return
    if decision := guard(payload):
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", **decision}}, sys.stdout)


if __name__ == "__main__":
    main()
