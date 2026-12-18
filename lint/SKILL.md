---
name: lint
description: set up software engineering instructions for this project
disable-model-invocation: true
---

`CHANGE.md`, `DATASTRUCT.md`, `UNITTEST.md` and `GIT.md` in this skill's directory hold the instructions. The first
three have sections, each a `# ` header line followed by bullet blocks. A bullet block is a line starting `+ **NAME**` and every
more-indented line after it: `**GENERAL**`, a language (`**RUST**`, `**TYPESCRIPT**`, `**CPP**`, `**PYTHON**`), or,
nested inside a language block, `**Extension (X)**` for language X.

Do these in order:
1. Read `CHANGE.md`, `DATASTRUCT.md`, `UNITTEST.md` and `GIT.md`.
2. Ask with AskUserQuestion, one call:
   - "Which languages? (1/2)" (multiSelect): `RUST`, `TYPESCRIPT`, `TSX`, `SVELTE`
   - "Which languages? (2/2)" (multiSelect): `CPP`, `CUDA`, `PYTHON`
   - "Add GIT.md lines?": `Yes`, `No`
3. Build the text, keeping the files' order:
   - from `CHANGE.md`, `DATASTRUCT.md` and `UNITTEST.md`, in this order: every header line and blank line, every
     `**GENERAL**` block, and the block of each selected language; TSX and SVELTE also select TYPESCRIPT, CUDA also selects CPP
   - inside a copied language block, an `**Extension (X)**` block only if X is selected
   - every line of `GIT.md` if its answer is `Yes`
4. Put the text into `<project>/CLAUDE.md`, creating the file if missing. A section is a `# ` header line and every
   line up to the next `# ` header line or the end of the file. For each section of the text, find the section of
   `CLAUDE.md` with the same header line whose other lines are mostly lines of these four files: replace it
   when found, otherwise append the section at the end.

Rules:
- Copy exact lines from these four files and only from them.
  Do not invent, reword or reorder.
- Leave every other line of `CLAUDE.md` as it is.
- Do not copy the files into the project, and do not add `@` includes of them.
