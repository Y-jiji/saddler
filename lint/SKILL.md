---
name: lint
description: set up software engineering instructions for this project
disable-model-invocation: true
---

`ACTION.md`, `DATASTRUCT.md`, `UNITTEST.md` and `GIT.md` in this skill's directory hold the instructions. A section is
a `# ` header line and every line up to the next `# ` header line or the end of the file. A bullet block is a line
starting `+ **NAME**` and every more-indented line after it: `**GENERAL**`, a language (`**RUST**`, `**TYPESCRIPT**`,
`**CPP**`, `**PYTHON**`), or, nested inside a language block, `**Extension (X)**` for language X.

Do these in order:
1. Read `ACTION.md`, `DATASTRUCT.md`, `UNITTEST.md` and `GIT.md`.
2. Ask with AskUserQuestion, one call:
   - "Which languages? (1/2)" (multiSelect): `RUST`, `TYPESCRIPT`, `TSX`, `SVELTE`
   - "Which languages? (2/2)" (multiSelect): `CPP`, `CUDA`, `PYTHON`
   - "Add GIT.md lines?": `Yes`, `No`
3. Build the text from `ACTION.md`, `DATASTRUCT.md`, `UNITTEST.md`, and `GIT.md` if its answer is `Yes`, in this
   order: every line except the block of each language not selected and, inside a kept language block, each
   `**Extension (X)**` block whose X is not selected; TSX and SVELTE also select TYPESCRIPT, CUDA also selects CPP
4. Find the folder that holds the project's docs, such as `docs/` or `doc/`; if there is none, use `docs/`, creating
   it. Write the text to `LINT.md` in that folder, replacing the file.
5. In `<project>/CLAUDE.md`, creating the file if missing, delete every section whose lines, header line aside, are
   mostly lines of these four files; then add an `@` line with the path of `LINT.md` from the project root, such as
   `@docs/LINT.md`, if the file has no such line.

Rules:
- Copy exact lines from these four files and only from them.
  Do not invent, reword or reorder.
- Leave every other line of `CLAUDE.md` as it is.
