#!/usr/bin/env python3
"""Read and append to a markdown search tree: the AND-OR tree of SKILL.md as a nested list, with one-way
marks [~], [✓], [✗] and [@], and a time bound on each item.

usage: mdst.py init FILE TITLE [SPAN] | show FILE [TAG] | add FILE PARENT KIND TITLE SPAN
       | start FILE TAG [COMMIT] | mark FILE TAG ✓|✗ [COMMIT] | watch FILE
"""

from __future__ import annotations

import fcntl
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Final, TypeAlias

ITEM: Final = re.compile(r"((?:    )*)- ([GAE])(\d+)(\[[~✓✗@]\])?(?:@([0-9a-f]{7,64}))?"
                         r"(?:<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)|\+(\w+))? (\S.*)")
COMMIT: Final = re.compile(r"[0-9a-f]{7,64}")
SPAN: Final = re.compile(r"(?:(\d+)h)?(?:(\d+)m)?")
CLOCK: Final = "%Y-%m-%dT%H:%M:%S"
POLL: Final = 5.0
INDENT: Final = "    "


class ListError(Exception):
    """A malformed list file, an unknown tag or kind, a bad title, a bad span, or an add, start or mark the rules
    forbid."""


class Status(Enum):
    """An item's mark, moving only forward: open, [~] started, then [✓], [✗] or [@] timed out."""

    OPEN = ""
    WORK = "[~]"
    PASS = "[✓]"
    FAIL = "[✗]"
    TIME = "[@]"


@dataclass
class Approach:
    """An A: a trial towards its parent G; it needs all its G's. Its limit is its span until start, then its
    deadline."""

    ident: int
    title: str
    state: Status
    limit: datetime | timedelta
    items: list[Goal]


@dataclass
class Goal:
    """A G: a goal; each A under it is an alternative trial, and each E under it tries to show it cannot succeed.
    Its limit is the deadline set at add, absent only on an unbounded root."""

    ident: int
    title: str
    state: Status
    stamp: str
    limit: datetime | None
    items: list[Approach | Invalidation]


@dataclass
class Invalidation:
    """An E: a trial to show its parent G cannot succeed; it needs all its G's. Its limit is its span until start,
    then its deadline."""

    ident: int
    title: str
    state: Status
    limit: datetime | timedelta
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
        """find(TAG); ListError when TAG or an ancestor is decided or timed out, or an A or E above TAG is not
        started."""
        trail = self.find(tag)
        if any(item.state in (Status.PASS, Status.FAIL, Status.TIME) for item in trail):
            raise ListError(f"{tag} or an ancestor is decided or timed out")
        if any(not isinstance(item, Goal) and item.state is not Status.WORK for item in trail[:-1]):
            raise ListError(f"an A or E above {tag} is not started")
        return trail

    def live(self) -> list[list[Item]]:
        """The trail to each open or [~] item with no [✓], [✗] or [@] item above it, in file order."""
        found: list[list[Item]] = []
        stack: list[list[Item]] = [[self.rootgoal]]
        while stack:
            trail = stack.pop()
            if trail[-1].state in (Status.OPEN, Status.WORK):
                found.append(trail)
                stack.extend([*trail, child] for child in reversed(trail[-1].items))
        return found

    def add(self, parent: str, kind: str, title: str, span: str) -> str:
        """Append an open child of KIND under reachable PARENT, as attach allows: a G due SPAN from now, or an A or E
        holding SPAN until start; ListError when PARENT is a started A or E; return its tag."""
        node = self.reach(parent)[-1]
        if not isinstance(node, Goal) and node.state is Status.WORK:
            raise ListError(f"{parent} is started and takes no more children")
        delta = checkspan(span)
        child = newitem(kind, self.nextfree.get(kind, 0), checktitle(title), Status.OPEN, "",
                        datetime.now() + delta if kind == "G" else delta)
        attach(node, child)
        self.nextfree[kind] += 1
        return tagof(child)

    def start(self, tag: str, commit: str) -> None:
        """Mark reachable TAG [~] and make it due its span from now; ListError unless it is an open A or E. The first
        under a G writes COMMIT as the G's stamp and marks the G [~]; a later one takes an empty COMMIT."""
        trail = self.reach(tag)
        item = trail[-1]
        if isinstance(item, Goal) or item.state is not Status.OPEN or not isinstance(item.limit, timedelta):
            raise ListError(f"{tag} is not an open A or E")
        goal = trail[-2]
        if goal.stamp and commit:
            raise ListError(f"{tagof(goal)} already starts from {goal.stamp}: start {tag} without a commit")
        if not goal.stamp:
            goal.stamp, goal.state = checkcommit(commit), Status.WORK
        item.state, item.limit = Status.WORK, datetime.now() + item.limit

    def mark(self, tag: str, status: Status, commit: str) -> str:
        """Mark reachable TAG [✓] when it is a started A or E holding no G, or [✗] when it is such an E; then
        settle its ancestors. An A's [✓] writes COMMIT as the stamp of each G that passes; an E's mark takes an
        empty COMMIT and returns its G's stamp."""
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
        settle(trail, commit)
        return trail[-2].stamp if isinstance(item, Invalidation) else ""

    def expire(self, now: datetime) -> list[str]:
        """Mark [@] each live item due at or before NOW, earliest first, then in file order, and settle its ancestors;
        return per item `TAG timed out`, plus `; continue G<n> from <commit>` for the nearest G above left live."""
        notices: list[str] = []
        while due := [trail for trail in self.live()
                      if isinstance(trail[-1].limit, datetime) and trail[-1].limit <= now]:
            trail = min(due, key=lambda each: each[-1].limit)
            trail[-1].state = Status.TIME
            settle(trail, "")
            cut = len(trail) - 1
            while cut and trail[cut - 1].state is Status.TIME:
                cut -= 1
            head = trail[cut - 1] if cut else None
            after = "" if head is None else f"; continue {tagof(head)}"
            if isinstance(head, Goal) and head.stamp:
                after += f" from {head.stamp}"
            notices.extend(f"{tagof(item)} timed out{after}" for item in trail[cut:])
        return notices

    def wakeup(self) -> datetime | None:
        """The earliest deadline of a live item; None when no live item has one."""
        return min((trail[-1].limit for trail in self.live() if isinstance(trail[-1].limit, datetime)), default=None)

    def show(self, tag: str) -> str:
        """TAG's ancestor lines, then TAG's subtree, each at its depth in the file."""
        trail = self.find(tag)
        heads = [lines(node, depth)[0] for depth, node in enumerate(trail[:-1])]
        return "\n".join([*heads, *lines(trail[-1], len(trail) - 1)])

    def render(self) -> str:
        """The file text: every item line in order."""
        return "\n".join(lines(self.rootgoal, 0)) + "\n"


def parse(text: str) -> GoalTree:
    """Parse file text; ListError naming the line unless it is item lines of one root G, depth steps of one, nesting
    attach allows, unique tags without leading zeros, a deadline on each G but an unbounded root; then audit the
    root."""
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
            raise ListError(f"line {number}: not an item line `- <G|A|E><n>[mark][@commit][<deadline|+span] TITLE`")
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
        try:
            limit = datetime.strptime(match[6], CLOCK) if match[6] else checkspan(match[7]) if match[7] else None
            node = newitem(kind, ident, match[8], Status(match[4] or ""), match[5] or "", limit)
            if trail:
                attach(trail[-1], node)
        except (ListError, ValueError) as error:
            raise ListError(f"line {number}: {error}") from None
        if not trail:
            if root is not None or not isinstance(node, Goal):
                raise ListError(f"line {number}: {tag} is a second root or a root that is not a G")
            root = node
        elif isinstance(node, Goal) and node.limit is None:
            raise ListError(f"line {number}: {tag} is not the root and needs a deadline")
        trail.append(node)
    if root is None:
        raise ListError("no root G")
    audit(root)
    return GoalTree(root, nextfree)


def audit(item: Item) -> None:
    """ListError unless, at and below ITEM, each mark is the verdict or, without one, [@], open, [~] on an A or E,
    [✓] on a leaf A, or [✓]/[✗] on a leaf E; an open A or E holds a span and open childless G's, a started one a
    deadline; a G has a stamp exactly when an A or E under it holds a deadline, that is, was started."""
    implied, leaf = verdict(item), not item.items
    if implied is not Status.OPEN:
        allowed = {implied}
    elif isinstance(item, Goal):
        allowed = {Status.WORK if item.stamp else Status.OPEN, Status.TIME}
    elif isinstance(item, Approach):
        allowed = {Status.OPEN, Status.WORK, Status.TIME} | ({Status.PASS} if leaf else set())
    else:
        allowed = {Status.OPEN, Status.WORK, Status.TIME} | ({Status.PASS, Status.FAIL} if leaf else set())
    if item.state not in allowed:
        raise ListError(f"{tagof(item)} cannot be {item.state.value or 'open'} with its children")
    if isinstance(item, Goal) and bool(item.stamp) != any(isinstance(child.limit, datetime) for child in item.items):
        raise ListError(f"{tagof(item)} must have a commit exactly when an A or E under it is started")
    if not isinstance(item, Goal) and item.state is not Status.TIME and (
            isinstance(item.limit, timedelta) != (item.state is Status.OPEN)):
        raise ListError(f"{tagof(item)} must hold a span while open and a deadline once started")
    if not isinstance(item, Goal) and item.state is Status.OPEN and any(
            child.state is not Status.OPEN or child.items for child in item.items):
        raise ListError(f"{tagof(item)} is not started, so its G's take no children or marks")
    for child in item.items:
        audit(child)


def verdict(item: Item) -> Status:
    """The status ITEM's children imply, OPEN for none: a G passes with an A[✓] and fails with an E[✓]; an A or E
    holding G's passes when all pass, fails when one fails, and times out when one times out. ListError when a G
    does both, or an A or E holds a G[✗] and a G[@]."""
    if isinstance(item, Goal):
        passed = any(isinstance(child, Approach) and child.state is Status.PASS for child in item.items)
        failed = any(isinstance(child, Invalidation) and child.state is Status.PASS for child in item.items)
        if passed and failed:
            raise ListError(f"{tagof(item)} has both an A[✓] and an E[✓]")
        return Status.PASS if passed else Status.FAIL if failed else Status.OPEN
    failed = any(child.state is Status.FAIL for child in item.items)
    timed = any(child.state is Status.TIME for child in item.items)
    if failed and timed:
        raise ListError(f"{tagof(item)} holds both a G[✗] and a G[@]")
    if failed or timed:
        return Status.FAIL if failed else Status.TIME
    return Status.PASS if item.items and all(child.state is Status.PASS for child in item.items) else Status.OPEN


def settle(trail: list[Item], commit: str) -> None:
    """Set each item of TRAIL above its last to its verdict, bottom up, until one is left undecided; a G that passes
    takes COMMIT as its stamp."""
    for parent in reversed(trail[:-1]):
        implied = verdict(parent)
        if implied is Status.OPEN:
            break
        parent.state = implied
        if isinstance(parent, Goal) and implied is Status.PASS:
            parent.stamp = commit


def newitem(kind: str, ident: int, title: str, state: Status, stamp: str, limit: datetime | timedelta | None) -> Item:
    """A childless G, A or E by KIND; ListError for another KIND, a G with a span, or an A or E without a limit."""
    if kind == "G" and not isinstance(limit, timedelta):
        return Goal(ident, title, state, stamp, limit, [])
    if kind == "A" and limit is not None:
        return Approach(ident, title, state, limit, [])
    if kind == "E" and limit is not None:
        return Invalidation(ident, title, state, limit, [])
    if kind not in ("G", "A", "E"):
        raise ListError(f"no kind {kind}: a kind is G, A or E")
    raise ListError(f"a {kind} cannot hold {limittext(limit) or 'no time bound'}: a G holds a deadline, "
                    "an A or E a span or a deadline")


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
    head = f"{INDENT * depth}- {tagof(item)}{item.state.value}{stamp}{limittext(item.limit)} {item.title}"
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


def checkspan(text: str) -> timedelta:
    """TEXT as a span like 45m, 2h or 1h30m; ListError unless it is one and above zero."""
    match = SPAN.fullmatch(text)
    span = timedelta(hours=int(match[1] or 0), minutes=int(match[2] or 0)) if match else timedelta()
    if span <= timedelta():
        raise ListError(f"{text!r} is not a span above zero like 45m, 2h or 1h30m")
    return span


def limittext(limit: datetime | timedelta | None) -> str:
    """LIMIT as written after the tag: `<` and a deadline, `+` and a canonical span, or nothing."""
    if isinstance(limit, datetime):
        return f"<{limit.strftime(CLOCK)}"
    if isinstance(limit, timedelta):
        hours, minutes = divmod(int(limit.total_seconds()) // 60, 60)
        return "+" + (f"{hours}h" if hours else "") + (f"{minutes}m" if minutes else "")
    return ""


def applyfile[Ty](path: Path, change: Callable[[GoalTree], Ty]) -> tuple[list[str], Ty]:
    """Under an exclusive flock on PATH's folder, parse PATH, mark [@] what is past due, then apply CHANGE to that
    tree; savefile once: the result, or only the timeouts when CHANGE raises ListError, and nothing when the text is
    unchanged; then print each notice as `mdst: ...` to stderr and re-raise any ListError. Return the notices and
    CHANGE's output."""
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        text = path.read_text(encoding="utf-8")
        tree = parse(text)
        notices = tree.expire(datetime.now())
        swept = tree.render()
        failure: ListError | None = None
        try:
            output = change(tree)
        except ListError as error:
            failure = error
        final = swept if failure else tree.render()
        if final != text:
            savefile(path, final, False)
        for notice in notices:
            print(f"mdst: {notice}", file=sys.stderr)
        if failure:
            raise failure
        return notices, output
    finally:
        os.close(folder)


def savefile(path: Path, text: str, create: bool) -> None:
    """Write TEXT to a fresh temp file beside PATH and fsync it, then os.replace it onto PATH, or with CREATE os.link it
    so an existing PATH fails with FileExistsError, and fsync the folder; readers and crashes see the old file or the
    new one whole."""
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temp.open("w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        if create:
            os.link(temp, path)
        else:
            os.replace(temp, path)
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    finally:
        temp.unlink(missing_ok=True)


def watch(path: Path) -> None:
    """Expire PATH under its lock until an item times out, sleeping outside the lock until the earliest deadline but
    at most POLL seconds, so an add or start made meanwhile is seen; return once applyfile has printed a notice, or
    once G1 is decided."""
    while True:
        notices, (wake, state) = applyfile(path, lambda tree: (tree.wakeup(), tree.rootgoal.state))
        if notices or state not in (Status.OPEN, Status.WORK):
            return
        wait = POLL if wake is None else (wake - datetime.now()).total_seconds()
        time.sleep(min(max(wait, 0.0), POLL))


def main(argv: list[str]) -> int:
    """Run one command; init writes through savefile with CREATE; on a usage error print the module docstring and
    return 2, and print a ListError as `mdst: ...` to stderr and return 1."""
    arity = {"init": (2, 3), "show": (1, 2), "add": (5, 5), "start": (2, 3), "mark": (3, 4), "watch": (1, 1)}
    if not argv or argv[0] not in arity or not arity[argv[0]][0] <= len(argv) - 1 <= arity[argv[0]][1]:
        print(__doc__, file=sys.stderr)
        return 2
    command, path, rest = argv[0], Path(argv[1]), argv[2:]
    marks = {"✓": Status.PASS, "✗": Status.FAIL}
    output = ""
    try:
        if command == "init":
            limit = datetime.now() + checkspan(rest[1]) if len(rest) > 1 else None
            root = Goal(1, checktitle(rest[0]), Status.OPEN, "", limit, [])
            savefile(path, GoalTree(root, {"G": 2, "A": 1, "E": 1}).render(), True)
        elif command == "watch":
            watch(path)
        elif command == "show":
            output = applyfile(path, lambda tree: tree.show(rest[0] if rest else tagof(tree.rootgoal)))[1]
        elif command == "add":
            output = applyfile(path, lambda tree: tree.add(rest[0], rest[1], rest[2], rest[3]))[1]
        elif command == "start":
            applyfile(path, lambda tree: tree.start(rest[0], rest[1] if len(rest) > 1 else ""))
        elif rest[1] not in marks:
            raise ListError("a mark is ✓ or ✗")
        else:
            output = applyfile(path, lambda tree: tree.mark(rest[0], marks[rest[1]], rest[2] if len(rest) > 2 else ""))[1]
    except (ListError, OSError) as error:
        print(f"mdst: {error}", file=sys.stderr)
        return 1
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
