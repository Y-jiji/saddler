#!/usr/bin/env python3
"""Read and append to a markdown search tree: the AND-OR tree of SKILL.md as a nested list, with one-way
marks [~], [✓] and [✗].

usage: mdst.py init FILE TITLE | show FILE [TAG] | add FILE PARENT KIND TITLE | start FILE TAG [COMMIT]
       | mark FILE TAG ✓|✗ [COMMIT]
"""

from __future__ import annotations

import fcntl
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final, TypeAlias

ITEM: Final = re.compile(r"((?:    )*)- ([GAE])(\d+)(\[~\]|\[✓\]|\[✗\])?(?:@([0-9a-f]{7,64}))? (\S.*)")
COMMIT: Final = re.compile(r"[0-9a-f]{7,64}")
INDENT: Final = "    "


class ListError(Exception):
    """A malformed list file, an unknown tag or kind, a bad title, or an add, start or mark the rules forbid."""


class Status(Enum):
    """An item's mark, moving only forward: open, [~] started, then [✓] or [✗]."""

    OPEN = ""
    WORK = "[~]"
    PASS = "[✓]"
    FAIL = "[✗]"


@dataclass
class Approach:
    """An A: a trial towards its parent G; it needs all its G's."""

    ident: int
    title: str
    state: Status
    items: list[Goal]


@dataclass
class Goal:
    """A G: a goal; each A under it is an alternative trial, and each E under it tries to show it cannot succeed."""

    ident: int
    title: str
    state: Status
    stamp: str
    items: list[Approach | Invalidation]


@dataclass
class Invalidation:
    """An E: a trial to show its parent G cannot succeed; it needs all its G's."""

    ident: int
    title: str
    state: Status
    items: list[Goal]


Item: TypeAlias = Goal | Approach | Invalidation


@dataclass
class GoalTree:
    """A parsed list: the root G and, per kind letter, the next number, one above its largest tag."""

    rootgoal: Goal
    nextfree: dict[str, int]

    def find(self, tag: str) -> list[Item]:
        """The items from the root down to the one tagged TAG; ListError when absent."""
        stack: list[list[Item]] = [[self.rootgoal]]
        while stack:
            trail = stack.pop()
            if tagof(trail[-1]) == tag:
                return trail
            stack.extend([*trail, child] for child in trail[-1].items)
        raise ListError(f"no item {tag}")

    def reach(self, tag: str) -> list[Item]:
        """find(TAG); ListError when TAG or an ancestor is decided, or an A or E above TAG is not started."""
        trail = self.find(tag)
        if any(item.state in (Status.PASS, Status.FAIL) for item in trail):
            raise ListError(f"{tag} or an ancestor is decided")
        if any(not isinstance(item, Goal) and item.state is not Status.WORK for item in trail[:-1]):
            raise ListError(f"an A or E above {tag} is not started")
        return trail

    def add(self, parent: str, kind: str, title: str) -> str:
        """Append an open child of KIND under reachable PARENT, as attach allows; ListError when PARENT
        is a started A or E; return its tag."""
        node = self.reach(parent)[-1]
        if not isinstance(node, Goal) and node.state is Status.WORK:
            raise ListError(f"{parent} is started and takes no more children")
        child = newitem(kind, self.nextfree.get(kind, 0), checktitle(title), Status.OPEN, "")
        attach(node, child)
        self.nextfree[kind] += 1
        return tagof(child)

    def start(self, tag: str, commit: str) -> None:
        """Mark reachable TAG [~]; ListError unless it is an open A or E. The first under a G writes COMMIT
        as the G's stamp and marks the G [~]; a later one takes an empty COMMIT."""
        trail = self.reach(tag)
        item = trail[-1]
        if isinstance(item, Goal) or item.state is not Status.OPEN:
            raise ListError(f"{tag} is not an open A or E")
        goal = trail[-2]
        if goal.stamp and commit:
            raise ListError(f"{tagof(goal)} already starts from {goal.stamp}: start {tag} without a commit")
        if not goal.stamp:
            goal.stamp, goal.state = checkcommit(commit), Status.WORK
        item.state = Status.WORK

    def mark(self, tag: str, status: Status, commit: str) -> str:
        """Mark reachable TAG [✓] when it is a started A or E holding no G, or [✗] when it is such an E;
        then set each ancestor to its verdict, up to the first left undecided. An A's [✓] writes COMMIT as
        the stamp of each G that passes; an E's mark takes an empty COMMIT and returns its G's stamp."""
        trail = self.reach(tag)
        item = trail[-1]
        leaf = not isinstance(item, Goal) and item.state is Status.WORK and not item.items
        if not leaf or not (status is Status.PASS or status is Status.FAIL and isinstance(item, Invalidation)):
            raise ListError(f"{tag} takes no {status.value or 'open'} mark: [✓] needs a started leaf A or E, "
                            "[✗] a started leaf E")
        if isinstance(item, Invalidation) and commit:
            raise ListError(f"{tag} is an E and takes no commit")
        if isinstance(item, Approach):
            commit = checkcommit(commit)
        item.state = status
        for parent in reversed(trail[:-1]):
            implied = verdict(parent)
            if implied is Status.OPEN:
                break
            parent.state = implied
            if isinstance(parent, Goal) and implied is Status.PASS:
                parent.stamp = commit
        return trail[-2].stamp if isinstance(item, Invalidation) else ""

    def show(self, tag: str) -> str:
        """TAG's ancestor lines, then TAG's subtree, each at its depth in the file."""
        trail = self.find(tag)
        heads = [lines(node, depth)[0] for depth, node in enumerate(trail[:-1])]
        return "\n".join([*heads, *lines(trail[-1], len(trail) - 1)])

    def render(self) -> str:
        """The file text: every item line in order."""
        return "\n".join(lines(self.rootgoal, 0)) + "\n"


def parse(text: str) -> GoalTree:
    """Parse file text; ListError naming the line unless it is item lines of one root G, depth steps
    of one, nesting attach allows, unique tags without leading zeros; then audit the root."""
    rows = text.split("\n")
    if rows[-1] == "":
        rows.pop()
    trail: list[Item] = []
    nextfree = {"G": 1, "A": 1, "E": 1}
    seen: set[str] = set()
    root: Goal | None = None
    for number, row in enumerate(rows, start=1):
        match = ITEM.fullmatch(row)
        if match is None or match[3] != str(int(match[3])):
            raise ListError(f"line {number}: not an item line `- <G|A|E><n>[mark] TITLE`")
        depth, kind, ident, tag = len(match[1]) // len(INDENT), match[2], int(match[3]), match[2] + match[3]
        if depth > len(trail):
            raise ListError(f"line {number}: {tag} indented more than one step below its parent")
        if tag in seen:
            raise ListError(f"line {number}: {tag} is a duplicate")
        if match[5] and kind != "G":
            raise ListError(f"line {number}: {tag} is not a G and takes no commit")
        seen.add(tag)
        nextfree[kind] = max(nextfree[kind], ident + 1)
        del trail[depth:]
        node = newitem(kind, ident, match[6], Status(match[4] or ""), match[5] or "")
        if not trail:
            if root is not None or not isinstance(node, Goal):
                raise ListError(f"line {number}: {tag} is a second root or a root that is not a G")
            root = node
        else:
            try:
                attach(trail[-1], node)
            except ListError as error:
                raise ListError(f"line {number}: {error}") from None
        trail.append(node)
    if root is None:
        raise ListError("no root G")
    audit(root)
    return GoalTree(root, nextfree)


def audit(item: Item) -> None:
    """ListError unless, in ITEM's subtree, each mark equals a decided verdict, or, with no verdict, is open,
    [~] on an A or E, [✓] on a leaf A, or [✓]/[✗] on a leaf E; and an open A or E holds only open childless G's.
    A G has a stamp exactly when an A or E under it is not open, and is [~] exactly when it has a stamp and no
    verdict."""
    implied, leaf = verdict(item), not item.items
    if implied is not Status.OPEN:
        allowed = {implied}
    elif isinstance(item, Goal):
        allowed = {Status.WORK if item.stamp else Status.OPEN}
    elif isinstance(item, Approach):
        allowed = {Status.OPEN, Status.WORK, Status.PASS} if leaf else {Status.OPEN, Status.WORK}
    else:
        allowed = {Status.OPEN, Status.WORK, Status.PASS, Status.FAIL} if leaf else {Status.OPEN, Status.WORK}
    if item.state not in allowed:
        raise ListError(f"{tagof(item)} cannot be {item.state.value or 'open'} with its children")
    if isinstance(item, Goal) and bool(item.stamp) != any(child.state is not Status.OPEN for child in item.items):
        raise ListError(f"{tagof(item)} must have a commit exactly when an A or E under it is started")
    if not isinstance(item, Goal) and item.state is Status.OPEN and any(
            child.state is not Status.OPEN or child.items for child in item.items):
        raise ListError(f"{tagof(item)} is not started, so its G's take no children or marks")
    for child in item.items:
        audit(child)


def verdict(item: Item) -> Status:
    """The status ITEM's children imply, OPEN for none: a G passes with an A[✓] and fails with an E[✓];
    an A or E holding G's passes when all pass and fails when one fails. ListError when a G does both."""
    if isinstance(item, Goal):
        passed = any(isinstance(child, Approach) and child.state is Status.PASS for child in item.items)
        failed = any(isinstance(child, Invalidation) and child.state is Status.PASS for child in item.items)
        if passed and failed:
            raise ListError(f"{tagof(item)} has both an A[✓] and an E[✓]")
        return Status.PASS if passed else Status.FAIL if failed else Status.OPEN
    if any(child.state is Status.FAIL for child in item.items):
        return Status.FAIL
    return Status.PASS if item.items and all(child.state is Status.PASS for child in item.items) else Status.OPEN


def newitem(kind: str, ident: int, title: str, state: Status, stamp: str) -> Item:
    """A childless G, A or E by KIND; ListError for another KIND."""
    if kind == "G":
        return Goal(ident, title, state, stamp, [])
    if kind == "A":
        return Approach(ident, title, state, [])
    if kind == "E":
        return Invalidation(ident, title, state, [])
    raise ListError(f"no kind {kind}: a kind is G, A or E")


def attach(parent: Item, child: Item) -> None:
    """Append CHILD to PARENT's items; ListError unless it is an A or E under a G, or a G under an A or E."""
    if isinstance(parent, Goal) and not isinstance(child, Goal):
        parent.items.append(child)
    elif not isinstance(parent, Goal) and isinstance(child, Goal):
        parent.items.append(child)
    else:
        raise ListError(f"{tagof(child)} cannot sit under {tagof(parent)}: an A or E goes under a G, "
                        "a G under an A or E")


def tagof(item: Item) -> str:
    """ITEM's tag: its kind letter and number."""
    kind = "G" if isinstance(item, Goal) else "A" if isinstance(item, Approach) else "E"
    return f"{kind}{item.ident}"


def lines(item: Item, depth: int) -> list[str]:
    """The item lines of ITEM's subtree, ITEM at DEPTH."""
    stamp = f"@{item.stamp}" if isinstance(item, Goal) and item.stamp else ""
    head = f"{INDENT * depth}- {tagof(item)}{item.state.value}{stamp} {item.title}"
    return [head, *(row for child in item.items for row in lines(child, depth + 1))]


def checktitle(title: str) -> str:
    """TITLE stripped; ListError when empty or holding a newline."""
    if len(title.strip().splitlines()) != 1:
        raise ListError("a title must be one non-empty line")
    return title.strip()


def checkcommit(commit: str) -> str:
    """COMMIT; ListError unless it is 7 to 64 lowercase hex digits."""
    if COMMIT.fullmatch(commit) is None:
        raise ListError(f"{commit!r} is not a commit: 7 to 64 lowercase hex digits")
    return commit


def applyfile(path: Path, change: Callable[[GoalTree], str]) -> str:
    """Under an exclusive flock on PATH's folder, parse PATH, apply CHANGE, write a temp file and
    os.replace it onto PATH, so readers see the old or new file whole; return CHANGE's output."""
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        tree = parse(path.read_text(encoding="utf-8"))
        output = change(tree)
        temp = path.with_name(f".{path.name}.tmp")
        temp.write_text(tree.render(), encoding="utf-8")
        os.replace(temp, path)
        return output
    finally:
        os.close(folder)


def main(argv: list[str]) -> int:
    """Run one command; on a usage error print the module docstring and return 2, and print
    a ListError as `mdst: ...` to stderr and return 1."""
    arity = {"init": (2, 2), "show": (1, 2), "add": (4, 4), "start": (2, 3), "mark": (3, 4)}
    if not argv or argv[0] not in arity or not arity[argv[0]][0] <= len(argv) - 1 <= arity[argv[0]][1]:
        print(__doc__, file=sys.stderr)
        return 2
    command, path, rest = argv[0], Path(argv[1]), argv[2:]
    marks = {"✓": Status.PASS, "✗": Status.FAIL}
    try:
        if command == "init":
            text = GoalTree(Goal(1, checktitle(rest[0]), Status.OPEN, "", []), {"G": 2, "A": 1, "E": 1}).render()
            with path.open("x", encoding="utf-8") as file:
                file.write(text)
            output = ""
        elif command == "show":
            tree = parse(path.read_text(encoding="utf-8"))
            output = tree.show(rest[0] if rest else tagof(tree.rootgoal))
        elif command == "add":
            output = applyfile(path, lambda tree: tree.add(rest[0], rest[1], rest[2]))
        elif command == "start":
            output = applyfile(path, lambda tree: tree.start(rest[0], rest[1] if len(rest) > 1 else "") or "")
        elif rest[1] not in marks:
            raise ListError("a mark is ✓ or ✗")
        else:
            output = applyfile(path, lambda tree: tree.mark(rest[0], marks[rest[1]], rest[2] if len(rest) > 2 else ""))
    except (ListError, OSError) as error:
        print(f"mdst: {error}", file=sys.stderr)
        return 1
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
