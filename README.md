<p align="center">
  <img src="banner.svg" alt="saddler — harness your project" width="100%">
</p>

# Saddler: Per-Project Harness Setup Wizard

Run `bash install.sh [NAME...]` to install all six skills in `~/.agents/skills/` and `SYSTEM.md` as `~/.codex/AGENTS.md`, or only the names given. Use `sys` for the instructions alone.

In Codex, type `$` and choose a skill.

- `$forkify` gives each session and subagent its own view of the project
- `$lint` sets up the production code guide
- `$autonomous` keeps a ledger for long tasks
- `$deslop` edits prose
- `$fig` draws academic figures
- `$ui` guides application design

Forkify needs Linux, Bash and Python 3.11 or newer. From a terminal in this checkout, run `bash install.sh forkify && python3 forkify/migrate.py . --setup`, then restart Codex. User `!` commands and agent Bash commands share one view per thread. Review the project hooks with `/hooks` and check that a shell command runs on a `session-` branch. Codex must permit the wrapper to write Git state and use mount namespaces. A workspace policy that protects `.git` can block it. See [forkify](forkify/SKILL.md) for the checks.

# Design

A rough model of producitivity is `PRODUCTIVITY ∝ #TASKS / (#TURNS * AVERAGE TURN TIME)`

This is a wrong model considering task difficulty or a task may set user backwards towards overall goal. 

But we assume it is true, since the agent is here to complete user tasks.  

We also assume human can capture agent errors instantly. 

## Minimize Redundant Turns

Count a turn as redundant if the agent does something user doesn't expect. 

Mitigation:
- Setup a feedback loop: build good enough unit tests
- Let the agent present a code skeleton: user know what will happen before it does
- Each term process one issue, so agent does not mix multiple jobs

## Minimize Average Turn Time

User must process agent's feedback. That takes time. 

Mitigation:
- Delay elaboration: less information, more turns, save reading time when you already know the context
- Make edits visible: user knows it immediately when things indeed go wrong
- Essential presets: so user doesn't have to enter them each time
- Progressive: stop at steps where human may disagree with the agent; let errors bubble earlier

## User Obligation

Agent's intelligence dilutes with context length. User must know that.  
