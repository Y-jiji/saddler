#!/usr/bin/env python3
"""Bring every project under a folder up to date with the current forkify hooks.

Each git repository root holding .codex is a project. Compare its hook entries and
hook files with the ones beside this file, fix what differs, and commit those .codex
changes onto the default branch when HEAD is on it. Dry run unless --apply. Run it
outside the sandbox, which hides other projects.
"""

import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Final

ROOT: Final = "~/Documents/Project"
NEW: Final = ("pretoolusewrite.py", "sessionstartsandbox.py")
SCRIPTS: Final = (
    "enter.sh", "sandbox.sh", "whitelist.sh",
    "holder.sh", "view.sh", "project.sh", "requestcheckpoint.sh", "forkshell.sh",
)
SKIP: Final = ("node_modules", "target")
COMMIT: Final = "chore(.codex): update forkify hooks"
WANTED: Final = json.loads(Path(__file__).with_name("hooks.json").read_text())["hooks"]


def configure(path: Path) -> str:
    """Add the startup setting without rewriting other TOML or replacing a user's BASH_ENV."""
    template = Path(__file__).with_name("config.toml").read_text()
    original = path.read_text() if path.exists() else ""
    config = tomllib.loads(original)
    policy = config.get("shell_environment_policy", {}).get("set", {})
    startup = tomllib.loads(template)["shell_environment_policy"]["set"]["BASH_ENV"]
    if "BASH_ENV" in policy:
        if policy["BASH_ENV"] != startup:
            raise ValueError("BASH_ENV already set")
        return original
    table = re.search(r"(?m)^\s*\[shell_environment_policy\.set\][ \t]*(?:#.*)?$", original)
    if table:
        updated = original[:table.end()] + "\n" + template.split("\n", 1)[1] + original[table.end():]
    else:
        updated = original + ("\n" if original else "") + template
    config.setdefault("shell_environment_policy", {}).setdefault("set", {})["BASH_ENV"] = startup
    if tomllib.loads(updated) != config:
        raise ValueError("cannot safely add BASH_ENV")
    return updated


def register(settings: dict) -> bool:
    """Refresh the two forkify entries and keep unrelated commands, even in a shared group."""
    hooks = settings.setdefault("hooks", {})
    found = False
    for event in list(hooks):
        groups = []
        for group in hooks[event]:
            kept = []
            for hook in group["hooks"]:
                if any("/.codex/hooks/" + name in hook.get("command", "") for name in NEW):
                    found = True
                else:
                    kept.append(hook)
            if kept:
                groups.append({**group, "hooks": kept})
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    for event, entries in WANTED.items():
        hooks.setdefault(event, []).extend(entries)
    return found


def findprojects(root: Path) -> list[Path]:
    """Every git repository root under root holding .codex, leaving out the home folder, without entering a
    project, a symlink, a dot-folder or SKIP, so a .codex below a project's root is left alone."""
    found = []
    home = Path.home().resolve()
    for folder, names, _ in os.walk(root):
        if ".codex" in names and os.path.isdir(os.path.join(folder, ".git")) and Path(folder).resolve() != home:
            found.append(Path(folder))
            names[:] = []
            continue
        names[:] = sorted(name for name in names if not name.startswith(".") and name not in SKIP)
    return sorted(found)


def git(project: Path, *words: str) -> subprocess.CompletedProcess[str]:
    """git in the project, its output captured."""
    return subprocess.run(["git", "-C", str(project), *words], capture_output=True, text=True)


def defaultbranch(project: Path) -> str:
    """The project's default branch: origin's HEAD, else main, else master; empty when it has none."""
    origin = git(project, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD").stdout.strip()
    for name in (origin.removeprefix("origin/"), "main", "master"):
        if name and git(project, "rev-parse", "-q", "--verify", "refs/heads/" + name).returncode == 0:
            return name
    return ""


def commit(project: Path, paths: list[Path], apply: bool) -> str:
    """The line saying whether the changed paths reach the default branch, and with apply the commit, which takes
    only the paths git does not ignore, only when HEAD is on that branch, and leaves other changes alone."""
    branch = defaultbranch(project)
    if not branch or git(project, "symbolic-ref", "-q", "HEAD").stdout.strip() != "refs/heads/" + branch:
        return "leave the .codex changes uncommitted: HEAD is not on the default branch"
    kept = [p for p in paths if git(project, "check-ignore", "-q", str(p)).returncode != 0]
    if not kept:
        return ""
    if apply:
        known = [str(p) for p in kept if p.exists() or git(project, "ls-files", "--error-unmatch", str(p)).returncode == 0]
        if known and (git(project, "add", "-A", "--", *known).returncode != 0
                      or git(project, "commit", "-q", "-m", COMMIT, "--", *known).returncode != 0):
            return "committing the .codex changes failed, they stay uncommitted"
    return "commit the .codex changes to " + branch


def migrate(project: Path, apply: bool, setup: bool = False) -> list[str]:
    """What updating one project does, one line per action, and with apply also
    does it; empty when it is current or does not use forkify. SHAME(TALLFUNC)"""
    here = Path(__file__).resolve().parent
    own = project / "forkify"
    source = own.resolve() == here
    if not setup and (own / Path(__file__).name).is_file():
        if source:
            return []
        files = [p.name for p in here.iterdir() if p.is_file()]
        differ = sorted(name for name in files
                        if not (own / name).is_file() or not filecmp.cmp(here / name, own / name, shallow=False))
        return ["forkify/ differs from this copy, pull it: " + ", ".join(differ)] if differ else []
    actions = []
    path = project / ".codex" / "hooks.json"
    hooksdir = project / ".codex" / "hooks"
    try:
        settings = json.loads(path.read_text()) if path.is_file() else {}
        if not isinstance(settings, dict):
            raise ValueError
    except (OSError, ValueError):
        if setup:
            raise SystemExit(f"cannot read {path}")
        return ["cannot read .codex/hooks.json, left as is"]
    before = json.dumps(settings, sort_keys=True)
    if not source:
        found = register(settings)
        if not setup and not found and not any((hooksdir / name).is_file() for name in NEW):
            return []
    config = path.with_name("config.toml")
    try:
        updated = configure(config)
    except (ValueError, OSError, AttributeError) as error:
        if setup:
            raise SystemExit(f"{config}: {error}") from error
        return [f"cannot update {config}: {error}"]
    copies = [name for name in (() if source else NEW) if not (hooksdir / name).is_file()
              or not filecmp.cmp(here / name, hooksdir / name, shallow=False)]
    actions += ["copy %s to .codex/hooks/" % name for name in copies]
    changed = [hooksdir / name for name in copies]
    if not config.exists() or updated != config.read_text():
        changed.append(config)
        actions.append("configure Bash startup in .codex/config.toml")
    if json.dumps(settings, sort_keys=True) != before:
        actions.append("register the forkify hook entries")
        changed.append(path)
    if apply:
        if copies:
            hooksdir.mkdir(parents=True, exist_ok=True)
        if config in changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            config.write_text(updated)
        for name in copies:
            shutil.copy2(here / name, hooksdir / name)
        if path in changed:
            path.write_text(json.dumps(settings, indent=2) + "\n")
    if changed and not setup and (line := commit(project, changed, apply)):
        actions.append(line)
    return actions


def installed() -> list[str]:
    """One line for each script in ~/.codex/saddler that differs from the ones beside this file."""
    here = Path(__file__).resolve().parent
    saddler = Path.home() / ".codex" / "saddler"
    return ["~/.codex/saddler/%s differs from this copy, run install.sh" % name for name in SCRIPTS
            if not (saddler / name).is_file() or not filecmp.cmp(here / name, saddler / name, shallow=False)]


def main() -> None:
    """Print the plan for every project under the given folder, ROOT by
    default; with --apply, carry it out."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root", nargs="?", default=ROOT,
                    help="folder to scan for .codex (default: %(default)s)")
    ap.add_argument("--apply", action="store_true",
                    help="change the projects instead of only printing")
    ap.add_argument("--setup", action="store_true", help="configure one project without committing")
    args = ap.parse_args()
    root = Path(args.root).expanduser()
    if args.setup:
        if not args.root or args.root == ROOT or not root.is_dir():
            ap.error("--setup requires an existing project folder")
        if installed():
            ap.error("install the current forkify scripts before setup")
        for action in migrate(root.resolve(), True, setup=True):
            print(action)
        return
    count = 0
    for project in findprojects(root):
        actions = migrate(project, args.apply)
        if actions:
            count += 1
            print(project)
            print("\n".join("  " + line for line in actions))
    for line in installed():
        print(line)
    if count == 0:
        print("no project under %s needs a change" % root)
    elif not args.apply:
        print("dry run; pass --apply to change these %d projects" % count)


if __name__ == "__main__":
    main()
