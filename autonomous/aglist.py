#!/usr/bin/env python3
"""Read and append to an A/G list: a markdown nested list where a G (Goal) is a deliverable whose A's
are alternatives, and an A (Approach) decomposes its G into G's or is a leaf.

usage: aglist.py init FILE TITLE | show FILE [TAG] | add FILE PARENT TITLE
"""

from __future__ import annotations

import fcntl
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

ITEM: Final = re.compile(r"((?:    )*)- ([GA])(\d+) (\S.*)")
INDENT: Final = "    "


class ListError(Exception):
    """A malformed A/G list file, an unknown tag, or a title that is not one non-empty line."""


@dataclass
class Approach:
    """An A: a way to deliver its parent G; all its G's are needed, and none makes it a leaf."""

    ident: int
    title: str
    items: list[Goal]


@dataclass
class Goal:
    """A G: a deliverable; each of its A's is an alternative way to deliver it."""

    ident: int
    title: str
    items: list[Approach]


@dataclass
class GoalTree:
    """A parsed A/G list: the root G and, per kind, the next number, one above its largest tag."""

    rootgoal: Goal
    nextgoal: int
    nextappr: int

    def find(self, tag: str) -> list[Goal | Approach]:
        """The items from the root down to the one tagged TAG; ListError when absent."""
        stack: list[list[Goal | Approach]] = [[self.rootgoal]]
        while stack:
            trail = stack.pop()
            if ("G" if isinstance(trail[-1], Goal) else "A", str(trail[-1].ident)) == (tag[:1], tag[1:]):
                return trail
            stack.extend([*trail, child] for child in trail[-1].items)
        raise ListError(f"no item {tag}")

    def add(self, parent: str, title: str) -> str:
        """Append a child under PARENT, an A under a G and a G under an A; return its tag."""
        node, title = self.find(parent)[-1], checktitle(title)
        if isinstance(node, Goal):
            node.items.append(Approach(self.nextappr, title, []))
            self.nextappr += 1
            return f"A{self.nextappr - 1}"
        node.items.append(Goal(self.nextgoal, title, []))
        self.nextgoal += 1
        return f"G{self.nextgoal - 1}"

    def show(self, tag: str) -> str:
        """TAG's ancestor lines, then TAG's subtree, each at its depth in the file."""
        trail = self.find(tag)
        heads = [lines(node, depth)[0] for depth, node in enumerate(trail[:-1])]
        return "\n".join([*heads, *lines(trail[-1], len(trail) - 1)])

    def render(self) -> str:
        """The file text: every item line in order."""
        return "\n".join(lines(self.rootgoal, 0)) + "\n"


def parse(text: str) -> GoalTree:
    """Parse file text; ListError naming the line unless it is item lines of one root G,
    depth steps of one, G and A alternating, unique tags without leading zeros."""
    rows = text.split("\n")
    if rows[-1] == "":
        rows.pop()
    trail: list[Goal | Approach] = []
    seen: set[str] = set()
    root: Goal | None = None
    for number, row in enumerate(rows, start=1):
        match = ITEM.fullmatch(row)
        if match is None or match[3] != str(int(match[3])):
            raise ListError(f"line {number}: not an item line `- G<n> TITLE` or `- A<n> TITLE`")
        depth, kind, ident, tag = len(match[1]) // len(INDENT), match[2], int(match[3]), match[2] + match[3]
        if depth > len(trail):
            raise ListError(f"line {number}: {tag} indented more than one step below its parent")
        if tag in seen:
            raise ListError(f"line {number}: {tag} is a duplicate")
        seen.add(tag)
        del trail[depth:]
        node: Goal | Approach = Goal(ident, match[4], []) if kind == "G" else Approach(ident, match[4], [])
        if not trail and (root is not None or not isinstance(node, Goal)):
            raise ListError(f"line {number}: {tag} is a second root or a root that is not a G")
        if not trail and isinstance(node, Goal):
            root = node
        elif isinstance(trail[-1], Goal) and isinstance(node, Approach):
            trail[-1].items.append(node)
        elif isinstance(trail[-1], Approach) and isinstance(node, Goal):
            trail[-1].items.append(node)
        else:
            raise ListError(f"line {number}: a {kind} under a {kind}")
        trail.append(node)
    if root is None:
        raise ListError("no root G")
    nextgoal = 1 + max(int(tag[1:]) for tag in seen if tag[0] == "G")
    nextappr = 1 + max((int(tag[1:]) for tag in seen if tag[0] == "A"), default=0)
    return GoalTree(root, nextgoal, nextappr)


def lines(item: Goal | Approach, depth: int) -> list[str]:
    """The item lines of ITEM's subtree, ITEM at DEPTH."""
    head = f"{INDENT * depth}- {'G' if isinstance(item, Goal) else 'A'}{item.ident} {item.title}"
    return [head, *(row for child in item.items for row in lines(child, depth + 1))]


def checktitle(title: str) -> str:
    """TITLE stripped; ListError when empty or holding a newline."""
    if len(title.strip().splitlines()) != 1:
        raise ListError("a title must be one non-empty line")
    return title.strip()


def appendfile(path: Path, parent: str, title: str) -> str:
    """Under an exclusive flock on PATH's folder, parse PATH, add TITLE under PARENT, write a temp file
    and os.replace it onto PATH, so readers see the old or new file whole; return the new tag."""
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        tree = parse(path.read_text(encoding="utf-8"))
        tag = tree.add(parent, title)
        temp = path.with_name(f".{path.name}.tmp")
        temp.write_text(tree.render(), encoding="utf-8")
        os.replace(temp, path)
        return tag
    finally:
        os.close(folder)


def main(argv: list[str]) -> int:
    """Run one command; print a ListError as `aglist: ...` to stderr and return 1."""
    arity = {"init": (2, 2), "show": (1, 2), "add": (3, 3)}
    if not argv or argv[0] not in arity or not arity[argv[0]][0] <= len(argv) - 1 <= arity[argv[0]][1]:
        print((__doc__ or "").strip().splitlines()[-1], file=sys.stderr)
        return 2
    command, path, rest = argv[0], Path(argv[1]), argv[2:]
    try:
        if command == "init":
            text = GoalTree(Goal(1, checktitle(rest[0]), []), 2, 1).render()
            with path.open("x", encoding="utf-8") as file:
                file.write(text)
            output = ""
        elif command == "show":
            tree = parse(path.read_text(encoding="utf-8"))
            output = tree.show(rest[0] if rest else f"G{tree.rootgoal.ident}")
        else:
            output = appendfile(path, rest[0], rest[1])
    except (ListError, OSError) as error:
        print(f"aglist: {error}", file=sys.stderr)
        return 1
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
