#!/usr/bin/env python3
"""Register lint imports for one Codex project, preserving other hooks."""

import json
import shutil
import sys
from pathlib import Path


def setup(root: Path) -> None:
    """Keep the hook in the project so it works without an installed skill."""
    config = root / ".codex"
    path = config / "hooks.json"
    source = Path(__file__).resolve().with_name("imports.py")
    target = source if source == root / "lint/imports.py" else config / "hooks/lintimports.py"
    if any(item.is_symlink() for item in (config, path, config / "hooks", target)):
        raise ValueError("refusing a symlink in the hook installation path")
    settings = json.loads(path.read_text()) if path.exists() else {}
    groups = settings.setdefault("hooks", {}).setdefault("SessionStart", [])
    command = 'python3 "$(git rev-parse --show-toplevel 2>/dev/null || pwd)/%s"' % target.relative_to(root)
    handler = {"type": "command", "command": command, "timeout": 10, "additionalContextLimit": 8192}
    config.mkdir(exist_ok=True)
    if target != source:
        target.parent.mkdir(exist_ok=True)
        if not target.exists() or target.read_bytes() != source.read_bytes():
            shutil.copyfile(source, target)
    if not any(hook.get("command") == command for group in groups for hook in group["hooks"]):
        groups.append({"hooks": [handler]})
        path.write_text(json.dumps(settings, indent=2) + "\n")
    print("Review the lint SessionStart hook in /hooks and start a new session.")


if __name__ == "__main__":
    setup(Path(sys.argv[1]).resolve())
