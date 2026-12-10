"""Correctness tests for autonomous/mdst.py, run as a command on throwaway files."""

import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

REPO: Final = Path(__file__).resolve().parent.parent
MDST: Final = REPO / "autonomous" / "mdst.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run mdst.py with ARGS, capturing text output."""
    return subprocess.run([sys.executable, str(MDST), *args], capture_output=True, text=True, encoding="utf-8",
                          timeout=120)


def redate(path: str, tag: str, when: datetime) -> None:
    """Rewrite the deadline of TAG in the list file at PATH to WHEN."""
    file = Path(path)
    text = re.sub(rf"(?m)^( *- {tag}(?!\d)\S*?<)\S+", lambda found: found[1] + when.isoformat(timespec="seconds"),
                  file.read_text(encoding="utf-8"), count=1)
    file.write_text(text, encoding="utf-8")


class MdstTest(unittest.TestCase):
    """mdst.py as a command, against a dict model of the tree."""

    def setUp(self) -> None:
        """A throwaway folder and the list file path in it."""
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.path = str(Path(holder.name) / "list.md")

    def test_fuzz(self) -> None:
        """Seeded random add/start/mark/show/watch, and lapse, which redates a live deadline into the year 2000, with
        unknown tags, kinds, marks, commits, spans and titles, and drop refused as an unknown command, on lists
        restarted once the root is decided: exit codes, new tags unseen before, each written deadline inside its
        call's window, file text, `show` output, and timeout notices on stderr for every call past usage checks,
        refused ones included, whose timeouts the model keeps, equal to a model of the rules after each op.
        SADDLER: SHAME(TALLFUNC)"""
        rng = random.Random(5)
        texts = ("probe the cache", "  padded  ", "- G9 fake", "<!-- note -->", "x [✓]", "", "two\nlines")
        spans = {"30m": ("30m", 30), "9h": ("9h", 540), "1h30m": ("1h30m", 90), "90m": ("1h30m", 90),
                 "0m": None, "5x": None, "": None}
        allowed = {"G": "AE", "A": "G", "E": "G"}
        title: dict[str, str] = {}
        kids: dict[str, list[str]] = {}
        parent: dict[str, str] = {}
        state: dict[str, str] = {}
        stamp: dict[str, str] = {}
        limit: dict[str, datetime | str | None] = {}
        count: dict[str, int] = {}
        lapses = 0

        def chain(tag: str) -> list[str]:
            """TAG's ancestors from the root, then TAG."""
            return [*chain(parent[tag]), tag] if tag in parent else [tag]

        def order(tag: str) -> list[str]:
            """TAG and every item under it, in file order."""
            return [tag, *(row for kid in kids[tag] for row in order(kid))]

        def reachable(tag: str) -> bool:
            """Whether TAG exists, nothing on its chain is decided, and every A or E above it is started."""
            path = chain(tag) if tag in title else []
            return (bool(path) and all(state[t] in ("", "~") for t in path)
                    and all(state[t] == "~" for t in path[:-1] if t[0] != "G"))

        def pending() -> list[str]:
            """Items holding a deadline with nothing decided on their chain, in file order."""
            return [t for t in order("G1")
                    if isinstance(limit[t], datetime) and all(state[c] in ("", "~") for c in chain(t))]

        def overdue() -> list[str]:
            """The pending items whose deadline has passed."""
            return [t for t in pending() if limit[t] <= datetime.now()]

        def implied(tag: str) -> str:
            """The mark TAG's children imply, empty for none."""
            marks = [(kid[0], state[kid]) for kid in kids[tag]]
            if tag[0] == "G":
                return "✓" if ("A", "✓") in marks else "✗" if ("E", "✓") in marks else ""
            if any(m in ("✗", "@") for _, m in marks):
                return "✗" if any(m == "✗" for _, m in marks) else "@"
            return "✓" if all(m == "✓" for _, m in marks) else ""

        def subtree(tag: str, depth: int) -> list[str]:
            """The model's item lines of TAG's subtree, TAG at DEPTH."""
            when = limit[tag]
            mark = (f"[{state[tag]}]" if state[tag] else "") + (f"@{stamp[tag]}" if stamp.get(tag) else "")
            mark += f"<{when.isoformat(timespec='seconds')}" if isinstance(when, datetime) else f"+{when}" if when else ""
            rows = (row for kid in kids[tag] for row in subtree(kid, depth + 1))
            return [f"{'    ' * depth}- {tag}{mark} {title[tag]}", *rows]

        def sweep() -> list[str]:
            """Time out each overdue item, earliest first, settling its chain as the tool does; return the notices."""
            notes: list[str] = []
            while due := overdue():
                tag = top = min(due, key=lambda t: limit[t])
                state[tag] = "@"
                while top in parent and implied(parent[top]):
                    top = parent[top]
                    state[top] = implied(top)
                head, path = parent.get(top, ""), chain(tag)
                tail = (f"; continue {head}" + (f" from {stamp[head]}" if stamp[head] else "")) if head else ""
                notes += [f"{t} timed out{tail}" for t in path[path.index(top):]]
            return notes

        def adopt(tag: str, low: datetime, minutes: int) -> None:
            """Take TAG's deadline from the file into the model, after checking it lies MINUTES past LOW to now."""
            found = re.search(rf"(?m)^ *- {tag}(?!\d)\S*?<(\S+)", Path(self.path).read_text(encoding="utf-8"))
            assert found is not None, tag
            when, span = datetime.fromisoformat(found[1]), timedelta(minutes=minutes)
            self.assertTrue(low + span <= when <= datetime.now() + span, (tag, when))
            limit[tag] = when

        self.assertEqual(run("init", self.path, "first").returncode, 0)
        self.assertEqual(run("init", self.path, "again").returncode, 1)
        for _ in range(150):
            if not title or state["G1"] not in ("", "~"):
                Path(self.path).unlink()
                low, bound = datetime.now().replace(microsecond=0), rng.choice(((), ("9h",)))
                self.assertEqual(run("init", self.path, " root goal ", *bound).returncode, 0)
                title, kids, parent, state, stamp = {"G1": "root goal"}, {"G1": []}, {}, {"G1": ""}, {"G1": ""}
                limit, count = {"G1": None}, {"G": 2, "A": 1, "E": 1}
                if bound:
                    adopt("G1", low, 540)
            op = rng.choice(("add", "add", "add", "add", "start", "start", "mark", "mark", "show", "drop", "lapse",
                             "watch"))
            if op == "lapse":
                if pending():
                    lapses += 1
                    tag = rng.choice(pending())
                    limit[tag] = datetime(2000, 1, 1) + timedelta(seconds=lapses)
                    redate(self.path, tag, limit[tag])
                continue
            op = "show" if op == "watch" and not overdue() else op
            sym = rng.choice(("✓", "✓", "✗", "?"))
            notes = sweep() if op in ("add", "start", "show", "watch") or op == "mark" and sym != "?" else []
            fits = {"add": lambda t: t[0] == "G" or state[t] == "", "mark": lambda t: state[t] == "~" and not kids[t],
                    "start": lambda t: t[0] != "G" and state[t] == "" and (bool(kids[t]) or rng.random() < 0.3)}
            good = [t for t in title if reachable(t) and fits.get(op, lambda t: True)(t)]
            pick = rng.random() < 0.8 and good
            tag = (rng.choices(good, [len(chain(t)) for t in good])[0] if pick
                   else rng.choice([*title, "G99", "A99", "X1"]))
            kind = rng.choice(allowed.get(tag[0], "G")) if rng.random() < 0.8 else rng.choice("GAEX")
            text, span, live = rng.choice(texts), rng.choice(list(spans)), reachable(tag)
            base = stamp.get(parent.get(tag, ""), "")
            commit = rng.choice(("2a363e5", "5c0ffee", "zz00zz0", "", ""))
            valid, hexed = bool(text.strip()) and "\n" not in text, bool(re.fullmatch(r"[0-9a-f]{7,64}", commit))
            leaf = live and state[tag] == "~" and not kids[tag]
            okay = {"add": live and kind in allowed[tag[0]] and (tag[0] == "G" or state[tag] == "") and valid
                    and spans[span] is not None,
                    "start": live and tag[0] != "G" and state[tag] == "" and (hexed if base == "" else commit == ""),
                    "mark": leaf and (sym == "✓" and tag[0] == "A" and hexed
                                      or sym in ("✓", "✗") and tag[0] == "E" and commit == ""),
                    "show": tag in title, "watch": True}.get(op)
            extra = (commit,) if commit else ()
            args = {"add": (tag, kind, text, span), "start": (tag, *extra), "mark": (tag, sym, *extra),
                    "watch": ()}.get(op, (tag,))
            low = datetime.now().replace(microsecond=0)
            done = run(op, self.path, *args)
            self.assertEqual(done.returncode, 2 if okay is None else 0 if okay else 1, (op, args, done.stderr))
            report = "".join(f"mdst: {note}\n" for note in notes)
            self.assertEqual(done.stderr if okay else done.stderr[:len(report)], report, (op, args))
            if okay and op == "add":
                new, count[kind] = f"{kind}{count[kind]}", count[kind] + 1
                self.assertEqual(done.stdout, new + "\n")
                title[new], kids[new], parent[new], state[new], stamp[new] = text.strip(), [], tag, "", ""
                kids[tag].append(new)
                limit[new] = spans[span][0]
                if kind == "G":
                    adopt(new, low, spans[span][1])
            elif okay and op == "start":
                state[tag] = "~"
                if not base:
                    state[parent[tag]], stamp[parent[tag]] = "~", commit
                adopt(tag, low, spans[limit[tag]][1])
            elif okay and op == "mark":
                self.assertEqual(done.stdout, f"{base}\n" if tag[0] == "E" else "")
                state[tag] = sym
                while tag in parent and implied(parent[tag]):
                    tag = parent[tag]
                    state[tag] = implied(tag)
                    stamp[tag] = commit if tag[0] == "G" and state[tag] == "✓" else stamp[tag]
            elif okay and op == "show":
                path = chain(tag)
                expect = [subtree(t, d)[0] for d, t in enumerate(path[:-1])] + subtree(tag, len(path) - 1)
                self.assertEqual(done.stdout, "\n".join(expect) + "\n")
            elif okay and op == "watch":
                self.assertEqual(done.stdout, "")
            self.assertEqual(Path(self.path).read_text(encoding="utf-8"), "\n".join(subtree("G1", 0)) + "\n")
        self.assertEqual(run("show", self.path).stdout, Path(self.path).read_text(encoding="utf-8"))

    def test_watch(self) -> None:
        """A refused `start A1` on a G2 redated into the past still records and reports both timeouts; watch blocks
        until A2, redated three seconds ahead, times out, then prints its notice on stderr and leaves A2[@]; once
        an A3[✓] passes G1 it returns at once with nothing."""
        self.assertEqual(run("init", self.path, "root").returncode, 0)
        self.assertEqual(run("add", self.path, "G1", "A", "one", "30m").stdout, "A1\n")
        self.assertEqual(run("add", self.path, "A1", "G", "sub", "30m").stdout, "G2\n")
        self.assertEqual(run("add", self.path, "G1", "A", "two", "30m").stdout, "A2\n")
        redate(self.path, "G2", datetime(2000, 1, 1))
        done = run("start", self.path, "A1", "2a363e5")
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stderr.startswith("mdst: A1 timed out; continue G1\nmdst: G2 timed out; continue G1\n"))
        self.assertIn("- A1[@]+30m one\n        - G2[@]<2000-01-01T00:00:00 sub\n", Path(self.path).read_text())
        self.assertEqual(run("start", self.path, "A2", "2a363e5").returncode, 0)
        redate(self.path, "A2", datetime.now() + timedelta(seconds=3))
        begin = time.monotonic()
        done = run("watch", self.path)
        self.assertGreaterEqual(time.monotonic() - begin, 1)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertEqual(done.stderr, "mdst: A2 timed out; continue G1 from 2a363e5\n")
        self.assertIn("- A2[@]<", Path(self.path).read_text())
        self.assertEqual(run("add", self.path, "G1", "A", "three", "30m").stdout, "A3\n")
        self.assertEqual(run("start", self.path, "A3").returncode, 0)
        self.assertEqual(run("mark", self.path, "A3", "✓", "5c0ffee").returncode, 0)
        done = run("watch", self.path)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_malformed(self) -> None:
        """show accepts three valid lists with bounds and refuses illegal nesting, two or no roots, a depth skip, a
        duplicate tag, a leading zero, a stray line, each mark or stamp that disagrees with the rules, a non-root G
        without a deadline, a span on a G or a started A, a deadline on an open A, an A left [~] above a G[@], and an
        A holding both a G[✗] and a G[@]."""
        d, s = "<2099-12-31T18:00:00", "+30m"
        valid = (f"- G1[✓]@5c0ffee a\n    - A1[✓]{d} b\n    - E1{s} c\n",
                 f"- G1[~]@2a363e5{d} a\n    - A1[✗]{d} b\n        - G2[✗]@2a363e5{d} c\n            - E1[✓]{d} d\n"
                 f"        - G3{d} f\n    - E2[~]{d} e\n        - G4{d} g\n            - A2+1h h\n",
                 f"- G1[~]@2a363e5 a\n    - A1[@]{d} b\n        - G2[@]@2a363e5{d} c\n            - A2[~]{d} d\n"
                 f"    - A3[@]{s} e\n        - G3[@]{d} f\n    - A4[@]{d} g\n    - E1[@]{d} h\n")
        cases = (f"- G1 a\n    - G2{d} b\n", f"- G1 a\n    - A1{s} b\n        - A2{s} c\n",
                 f"- G1 a\n    - A1{s} b\n        - E1{s} c\n", f"- A1{s} a\n", f"- G1 a\n- G2{d} b\n", "",
                 f"- G1 a\n        - A1{s} b\n", f"- G1 a\n    - A1{s} b\n    - A1{s} c\n", "- G01 a\n", "- G1 a\n\n",
                 "- G1[x] a\n", "- G1[✓]@5c0ffee a\n", f"- G1[~]@2a363e5 a\n    - A1[✓]{d} b\n",
                 f"- G1[~]@2a363e5 a\n    - E1[✓]{d} b\n", f"- G1[~]@2a363e5 a\n    - A1[✗]{d} b\n",
                 f"- G1[~]@2a363e5 a\n    - A1[~]{d} b\n        - G2[✓]@5c0ffee{d} c\n",
                 f"- G1[✓]@5c0ffee a\n    - A1[✓]{d} b\n        - G2{d} c\n",
                 f"- G1[✓]@5c0ffee a\n    - A1[✓]{d} b\n    - E1[✓]{d} c\n",
                 f"- G1 a\n    - A1{s} b\n        - G2{d} c\n            - A2{s} d\n",
                 f"- G1[~] a\n    - A1[~]{d} b\n", f"- G1 a\n    - A1[~]{d} b\n", "- G1[~]@2a363e5 a\n",
                 f"- G1@2a363e5 a\n    - A1{s} b\n",
                 f"- G1[~]@2a363e5 a\n    - A1[~]@2a363e5{d} b\n", f"- G1[~]@2A363E5 a\n    - A1[~]{d} b\n",
                 f"- G1[~]@2a363e5 a\n    - A1[~]{d} b\n        - G2 c\n", f"- G1{s} a\n",
                 f"- G1[~]@2a363e5 a\n    - A1[~]{s} b\n", f"- G1 a\n    - A1{d} b\n", "- G1 a\n    - A1 b\n",
                 f"- G1[~]@2a363e5 a\n    - A1[~]{d} b\n        - G2[@]{d} c\n",
                 f"- G1[~]@2a363e5 a\n    - A1[✗]{d} b\n        - G2[✗]@2a363e5{d} c\n            - E1[✓]{d} d\n"
                 f"        - G3[@]{d} f\n",
                 f"- G1[@]@5c0ffee a\n    - A1[✓]{d} b\n", "- G1<2026-13-10T18:00:00 a\n", "- G1 a\n    - A1+0m b\n")
        for body in valid:
            Path(self.path).write_text(body, encoding="utf-8")
            self.assertEqual(run("show", self.path).returncode, 0, body)
        for body in cases:
            Path(self.path).write_text(body, encoding="utf-8")
            self.assertEqual(run("show", self.path).returncode, 1, body)


if __name__ == "__main__":
    unittest.main()
