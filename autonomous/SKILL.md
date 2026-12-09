---
name: autonomous
description: achieve a task using an AND-OR tree
disable-model-invocation: true
---

Work the task the user gave with `/autonomous` as a search tree kept in one file. First ask the user for the file's
path. If the file exists, `show` it and resume; otherwise `init` it with the task as G1. For an open goal, add
approaches (A) that could reach it and invalidations (E) that could prove it impossible. Give an A or E all its goals,
then `start` it and work below it. Mark a finished leaf; the tool decides the items above it. Before each step, `show`
the tree and continue under a started item before starting another. Stop when G1 is `[✓]` or `[✗]` and report the
tree. If a goal has nothing left to try, ask the user.

`mdst.py` is in this skill's directory; run it as `uv run <this skill's directory>/mdst.py`:
```
init  FILE TITLE               create FILE with root G1
show  FILE [TAG]               print TAG's ancestors and subtree; the whole tree without TAG
add   FILE PARENT KIND TITLE   append an open G, A or E under PARENT; print its tag
start FILE TAG                 mark an open A or E [~]
mark  FILE TAG ✓|✗             mark a started leaf A [✓], or a started leaf E [✓] or [✗]
```

```
- G1 Ship the tool
    - A1[~] Python CLI
        - G2[✓] Parser
            - A2[✓] Recursive descent
        - G3 Edit operations
            - E2[✗] Show the list format cannot hold edits
    - E1 Show no CLI can reach the file
```

Rules:
- A `G` is a goal, an `A` an approach towards its parent G, an `E` an attempt to show its parent G cannot succeed.
- A G holds A's and E's; an A or E holds G's and needs all of them; the root is one G. An E never sits directly
  under an A: to fail an approach, invalidate one of its goals.
- No mark means open, `[~]` started, `[✓]` succeeded, `[✗]` failed. Marks only move forward, titles never change,
  and nothing is deleted.
- You `start` an open A or E. You `mark` a started A or E holding no G `[✓]`, and a started E holding no G `[✗]`
  when you cannot find evidence.
- The tool sets the rest: a G is `[✓]` when an A under it is `[✓]`, and `[✗]` when an E under it is `[✓]`; an A or
  E holding G's is `[✓]` when all its G's are `[✓]`, and `[✗]` when one is `[✗]`.
- A leaf A cannot fail. If it does not work, leave it `[~]` and add another A or an E to its goal.
- A started A or E takes no new children, so add its G's before `start`. Start an A or E before working on
  anything below it.
- A `[✓]` or `[✗]` item freezes everything under it.
- Mark `[✓]` only after checking the result: a passing test, a command's output, or a source you can cite.
- Commit the tree file with your work when it is inside the project.
