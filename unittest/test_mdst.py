"""Correctness tests for autonomous/mdst.py, run as a command on throwaway files."""

import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Final

REPO: Final = Path(__file__).resolve().parent.parent
MDST: Final = REPO / "autonomous" / "mdst.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run mdst.py with ARGS, capturing text output."""
    return subprocess.run([sys.executable, str(MDST), *args], capture_output=True, text=True, encoding="utf-8")


class MdstTest(unittest.TestCase):
    """mdst.py as a command, against a dict model of the tree."""

    def setUp(self) -> None:
        """A throwaway folder and the list file path in it."""
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.path = str(Path(holder.name) / "list.md")

    def test_fuzz(self) -> None:
        """Seeded random add/start/mark/show with unknown tags, kinds, marks, commits and titles, and drop refused as an
        unknown command, on lists restarted once the root is decided: exit codes, new tags unseen before,
        file text and `show` output equal to a model of the rules after each op.
        SADDLER: SHAME(TALLFUNC)"""
        rng = random.Random(5)
        texts = ("probe the cache", "  padded  ", "- G9 fake", "<!-- note -->", "x [✓]", "", "two\nlines")
        allowed = {"G": "AE", "A": "G", "E": "G"}
        title: dict[str, str] = {}
        kids: dict[str, list[str]] = {}
        parent: dict[str, str] = {}
        state: dict[str, str] = {}
        stamp: dict[str, str] = {}
        count: dict[str, int] = {}

        def chain(tag: str) -> list[str]:
            """TAG's ancestors from the root, then TAG."""
            return [*chain(parent[tag]), tag] if tag in parent else [tag]

        def reachable(tag: str) -> bool:
            """Whether TAG exists, nothing on its chain is decided, and every A or E above it is started."""
            path = chain(tag) if tag in title else []
            return (bool(path) and all(state[t] in ("", "~") for t in path)
                    and all(state[t] == "~" for t in path[:-1] if t[0] != "G"))

        def implied(tag: str) -> str:
            """The mark TAG's children imply, empty for none."""
            marks = [(kid[0], state[kid]) for kid in kids[tag]]
            if tag[0] == "G":
                return "✓" if ("A", "✓") in marks else "✗" if ("E", "✓") in marks else ""
            return "✗" if any(m == "✗" for _, m in marks) else "✓" if all(m == "✓" for _, m in marks) else ""

        def subtree(tag: str, depth: int) -> list[str]:
            """The model's item lines of TAG's subtree, TAG at DEPTH."""
            mark = (f"[{state[tag]}]" if state[tag] else "") + (f"@{stamp[tag]}" if stamp.get(tag) else "")
            rows = (row for kid in kids[tag] for row in subtree(kid, depth + 1))
            return [f"{'    ' * depth}- {tag}{mark} {title[tag]}", *rows]

        self.assertEqual(run("init", self.path, "first").returncode, 0)
        self.assertEqual(run("init", self.path, "again").returncode, 1)
        for _ in range(120):
            if not title or state["G1"] in ("✓", "✗"):
                Path(self.path).unlink()
                self.assertEqual(run("init", self.path, " root goal ").returncode, 0)
                title, kids, parent, state, stamp = {"G1": "root goal"}, {"G1": []}, {}, {"G1": ""}, {"G1": ""}
                count = {"G": 2, "A": 1, "E": 1}
            op = rng.choice(("add", "add", "add", "add", "start", "start", "mark", "mark", "show", "drop"))
            fits = {"add": lambda t: t[0] == "G" or state[t] == "", "mark": lambda t: state[t] == "~" and not kids[t],
                    "start": lambda t: t[0] != "G" and state[t] == "" and (bool(kids[t]) or rng.random() < 0.3)}
            good = [t for t in title if reachable(t) and fits.get(op, lambda t: True)(t)]
            pick = rng.random() < 0.8 and good
            tag = (rng.choices(good, [len(chain(t)) for t in good])[0] if pick
                   else rng.choice([*title, "G99", "A99", "X1"]))
            kind = rng.choice(allowed.get(tag[0], "G")) if rng.random() < 0.8 else rng.choice("GAEX")
            text, sym, live = rng.choice(texts), rng.choice(("✓", "✓", "✗", "?")), reachable(tag)
            base = stamp.get(parent.get(tag, ""), "")
            commit = rng.choice(("2a363e5", "5c0ffee", "zz00zz0", "", ""))
            valid, hexed = bool(text.strip()) and "\n" not in text, bool(re.fullmatch(r"[0-9a-f]{7,64}", commit))
            leaf = live and state[tag] == "~" and not kids[tag]
            okay = {"add": live and kind in allowed[tag[0]] and (tag[0] == "G" or state[tag] == "") and valid,
                    "start": live and tag[0] != "G" and state[tag] == "" and (hexed if base == "" else commit == ""),
                    "mark": leaf and (sym == "✓" and tag[0] == "A" and hexed
                                      or sym in ("✓", "✗") and tag[0] == "E" and commit == ""),
                    "show": tag in title}.get(op)
            extra = (commit,) if commit else ()
            args = {"add": (tag, kind, text), "start": (tag, *extra), "mark": (tag, sym, *extra)}.get(op, (tag,))
            done = run(op, self.path, *args)
            self.assertEqual(done.returncode, 2 if okay is None else 0 if okay else 1, (op, args, done.stderr))
            if okay and op == "add":
                new, count[kind] = f"{kind}{count[kind]}", count[kind] + 1
                self.assertEqual(done.stdout, new + "\n")
                title[new], kids[new], parent[new], state[new], stamp[new] = text.strip(), [], tag, "", ""
                kids[tag].append(new)
            elif okay and op == "start":
                state[tag] = "~"
                if not base:
                    state[parent[tag]], stamp[parent[tag]] = "~", commit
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
            self.assertEqual(Path(self.path).read_text(encoding="utf-8"), "\n".join(subtree("G1", 0)) + "\n")
        self.assertEqual(run("show", self.path).stdout, Path(self.path).read_text(encoding="utf-8"))

    def test_malformed(self) -> None:
        """show accepts two valid lists and refuses illegal nesting, two or no roots, a depth skip, a duplicate
        tag, a leading zero, a stray line, and each mark or stamp that disagrees with the rules."""
        valid = ("- G1[✓]@5c0ffee a\n    - A1[✓] b\n    - E1 c\n",
                 "- G1[~]@2a363e5 a\n    - A1[✗] b\n        - G2[✗]@2a363e5 c\n            - E1[✓] d\n"
                 "        - G3 f\n    - E2[~] e\n        - G4 g\n            - A2 h\n")
        cases = ("- G1 a\n    - G2 b\n", "- G1 a\n    - A1 b\n        - A2 c\n", "- G1 a\n    - A1 b\n        - E1 c\n",
                 "- A1 a\n", "- G1 a\n- G2 b\n", "", "- G1 a\n        - A1 b\n", "- G1 a\n    - A1 b\n    - A1 c\n",
                 "- G01 a\n", "- G1 a\n\n", "- G1[x] a\n", "- G1[✓]@5c0ffee a\n", "- G1[~]@2a363e5 a\n    - A1[✓] b\n",
                 "- G1[~]@2a363e5 a\n    - E1[✓] b\n", "- G1[~]@2a363e5 a\n    - A1[✗] b\n",
                 "- G1[~]@2a363e5 a\n    - A1[~] b\n        - G2[✓]@5c0ffee c\n",
                 "- G1[✓]@5c0ffee a\n    - A1[✓] b\n        - G2 c\n",
                 "- G1[✓]@5c0ffee a\n    - A1[✓] b\n    - E1[✓] c\n",
                 "- G1 a\n    - A1 b\n        - G2 c\n            - A2 d\n",
                 "- G1[~] a\n    - A1[~] b\n", "- G1 a\n    - A1[~] b\n", "- G1[~]@2a363e5 a\n",
                 "- G1@2a363e5 a\n    - A1 b\n",
                 "- G1[~]@2a363e5 a\n    - A1[~]@2a363e5 b\n", "- G1[~]@2A363E5 a\n    - A1[~] b\n")
        for body in valid:
            Path(self.path).write_text(body, encoding="utf-8")
            self.assertEqual(run("show", self.path).returncode, 0, body)
        for body in cases:
            Path(self.path).write_text(body, encoding="utf-8")
            self.assertEqual(run("show", self.path).returncode, 1, body)


if __name__ == "__main__":
    unittest.main()
