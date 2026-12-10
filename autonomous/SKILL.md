---
name: autonomous
description: structured ledger for autonomous tasks. trigger when on goal start, update or goal not reached. 
---

Work the task the user gave with `/autonomous` as a search tree kept in one file. First ask the user for the file's
path. If the file exists, `show` it and resume; otherwise `init` it with the task as G1. For an open goal, add
approaches (A) that could reach it and invalidations (E) that could prove it impossible. Each A is one complete version.
Each test or profile you run is a G under the A or E it serves, and every run is journaled in a commit.
The first A or E started under a G writes the current commit on the G; reset the code to the G's commit before
starting another A or E and whenever an E closes. Give an A or E all its goals, then `start` it and work below it.
Finish a leaf A by committing and marking it `✓` with that commit, which goes on each G it completes; the tool
decides the items above it. Give every item a time bound: a G's runs from `add`, an A's or E's from `start`; only
G1's is optional. After each `start`, run `watch` in the background. When a timeout is printed, by `watch` or by any
other command, stop all work under the timed-out item, reset the code to the printed commit, and continue under the
printed G. Before each step, `show` the tree and continue under a started item before starting another. Stop when G1
is `[✓]`, `[✗]` or `[@]` and report the tree. If a goal has nothing left to try, ask the user.

`mdst.py` is in this skill's directory; run it as `uv run <this skill's directory>/mdst.py`:
```
init  FILE TITLE [SPAN]            create FILE with root G1, due SPAN from now if given
show  FILE [TAG]                   print TAG's ancestors and subtree; the whole tree without TAG
add   FILE PARENT KIND TITLE SPAN  append an open G, A or E under PARENT; a G is due SPAN from now,
                                   an A or E SPAN after its start; print its tag
start FILE TAG [COMMIT]            mark an open A or E [~]; the first one under a G writes COMMIT on that G
mark  FILE TAG ✓|✗ [COMMIT]        mark a started leaf A [✓] and write COMMIT on each G that passes,
                                   or mark a started leaf E [✓] or [✗] and print its G's commit to reset to
watch FILE                         wait until an item times out and its notice is printed
```
Before it acts, every command marks `[@]` each item past due and prints
`mdst: TAG timed out; continue G<n> from <commit>` on stderr, even when the command is then refused.

```
- G1[~]@2a363e5 Optimize for 10x throughput
    - A1[~]<2026-12-10T18:00:00 Optimize `fn vectorize` and `fn parse` by reducing redundant data movement. 
        - G2[✓]@5c0ffee<2026-12-10T17:00:00 Show majority of cycles in `fn vectorize` and `fn parse` are wasted on data movement. 
            - A2[✓]<2026-12-10T16:30:00 Run `perf ...` on test server
        - G3[✓]@5c0ffee<2026-12-10T17:30:00 Implement zero copy data movement
            - A3[@]<2026-12-10T17:10:00 Implement unaligned masked load and verify
            - E2[✗]<2026-12-10T17:20:00 Show data movement cannot be removed using oracle load
            - A4[✓]<2026-12-10T17:25:00 Remove prefetch and implement masked load
```

Rules:
- A `G` is a goal, an `A` an approach towards its parent G, an `E` an attempt to show its parent G cannot succeed.
- Getting a test result is a goal. Each test, profile or benchmark run is a G under the A or E it serves, titled with
  the command and the result needed, like `cargo test passes` or `Profile cargo bench lex`. A leaf A under that G
  runs the command. Run no test outside such an A.
- Commit after every run, passing or failing, as an empty commit when nothing changed, with message
  `<A tag>: <command> => <result>`. Mark the A `[✓]` with the commit of the run whose result meets its G.
- A G holds A's and E's; an A or E holds G's and needs all of them; the root is one G. An E never sits directly
  under an A: to fail an approach, invalidate one of its goals.
- No mark means open, `[~]` started, `[✓]` succeeded, `[✗]` failed, `[@]` timed out. Marks only move forward, titles
  never change, and nothing is deleted.
- SPAN is like `45m`, `2h` or `1h30m`. A G shows its deadline (`<...`), an open A or E its span (`+...`), a started
  one its deadline. Deadlines never move.
- A G carries a commit: `G[~]@<base>` once its first A or E starts, `G[✓]@<result>` once an A under it succeeds.
  Starting another A or E does not change it, and A's can still be added.
- Every A or E under a G starts from the G's base: reset the code to it before starting one, and again when an E
  closes.
- You `start` an open A or E, giving the current commit when it is the first under its G. You `mark` a started A
  holding no G `[✓]` with the commit of its version, and a started E holding no G `[✓]`, or `[✗]` when you cannot
  find evidence.
- The tool sets the rest: a G is `[✓]` when an A under it is `[✓]`, and `[✗]` when an E under it is `[✓]`; an A or
  E holding G's is `[✓]` when all its G's are `[✓]`, and `[✗]` when one is `[✗]`.
- The tool marks `[@]` an item past its deadline with nothing decided above it. An A or E is `[@]` when one of its
  G's is `[@]`; a G stays live when an A or E under it times out.
- A leaf A cannot fail. If it does not work, leave it `[~]` and add another A or an E to its goal.
- When an A or E times out, add another A or E to its G; do not continue the old one.
- A started A or E takes no new children, so add its G's, test G's included, before `start`. Start an A or E before
  working on anything below it.
- A `[✓]`, `[✗]` or `[@]` item freezes everything under it: nobody works there.
- Mark `[✓]` only after checking the result: a passing test, a command's output, or a source you can cite.
- Commit the tree file with your work when it is inside the project.
