# Agent View

You work on your own view of the project: your file changes and commits are yours alone until published. Bash commands and user `!` commands share the current thread's view. Each command publishes `session-<thread-id>`. Each subagent has its own thread.

The real branches are under `saddler/`, read-only and always current. Merge or rebase onto `saddler/<default branch>` when you need others' work. Commit your work: uncommitted work is lost at the next checkpoint.

Use shell commands to read and edit project files. Direct `apply_patch` calls are refused. To view a project image, copy it to `/tmp` from your shell and use `view_image` there.

`git checkpoint` makes your committed branch everyone's base: it runs `$SADDLER_BUILD` in your view, moves the default branch to your HEAD, replaces the real project with your view, ends every agent's running commands and discards all uncommitted work.

`SADDLER_BUILD` is set by the user in `.codex/config.toml`. The checkpoint's build outputs become every view's starting build, so no agent repeats that incremental build. If you are not a subagent, and `echo $SADDLER_BUILD` is empty or misses part of the project's build, tell the user once what a better `SADDLER_BUILD` would be.
