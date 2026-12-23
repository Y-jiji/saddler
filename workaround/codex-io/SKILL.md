---
name: codex-io
description: Install or check the Bash wrapper that moves Codex logs, catalog caches and shell snapshots to private Linux tmpfs while keeping sessions resumable.
---

Do these in order:
1. Check the real CLI with `command codex --version` and `command codex --help`. It needs `--no-daemon`. Check `command -v bwrap flock sha256sum realpath`. Bubblewrap needs permission to create mount namespaces. Check `stat -f -c %T "${XDG_RUNTIME_DIR:-/run/user/$UID}"` prints `tmpfs`. The folder must belong to the user with mode 700.
2. From this skill's directory, run `bash install.sh` for installation. For a check only, skip installation. Run outside a Forkify view when the home folder is read-only.
3. In a new interactive Bash, check `type codex`, then `codex --version`. Use `command codex` to bypass the function for one invocation.
4. Run `python3 verify.py` from the skill directory for a local persistence check. It starts two Codex app servers with a throwaway home, checks all five cache and snapshot mounts, removes the test logs and caches between runs and resumes the saved thread. No model turn or user history is needed.

What changes:
- The installer copies the wrapper to `~/.codex/saddler/codex-io.sh` and registers `codex()` in a marked `~/.bashrc` block. It owns only this block. To undo, remove that block and open a new Bash.
- Local sessions use `--no-daemon` so an existing shared server cannot retain its disk log destination. The explicit app-server command uses its own `--log-dir`. Remote operations, management commands and explicit log destinations pass through.
- Logs go to `$XDG_RUNTIME_DIR/codex-logs` or `/run/user/$UID/codex-logs`. Concurrent clients share that folder. Do not delete live databases or journals. Logs use memory, may be swapped and can disappear at logout or reboot. An unsuitable runtime directory produces a warning and normal disk logging.
- Bubblewrap mounts a private tmpfs copy of `models_cache.json` and empty directories for `cache/codex_apps_tools`, `cache/codex_apps_server_info`, `cache/remote_plugin_catalog` and `shell_snapshots`. Only the wrapped process and its children see the mounts. Each Codex home reuses its own `codex-cache-*` directory under the runtime directory until cleared. The model cache is seeded from disk once. Other catalogs refill on demand.
- Existing disk files remain in place. Empty mount points may be created. If mounting is unavailable or a target is a symlink, the wrapper warns and redirects only logs. Like logs, tmpfs caches may swap. Avoid clearing them while Codex is running.
- Session history, state databases, settings, credentials and project files stay in their normal locations. Session writes still reach disk. Existing logs stay where they are.
- This applies to Bash invocations of the function. Desktop clients and programs launching the executable directly are unaffected. On 0.180.0, the CLI can warn that `-c log_dir=...` is deprecated. The model cache uses in-place writes on this version. Recheck that behavior and run `verify.py` after upgrades.

Why:
- [Idle I/O #20563](https://github.com/openai/codex/issues/20563) and [feedback logs #28224](https://github.com/openai/codex/issues/28224) report repeated writes to the SQLite diagnostics journal. A stable database size can hide that traffic.
- [Codex configuration](https://github.com/openai/codex/blob/main/codex-rs/core/src/config/mod.rs) routes local logs separately when `log_dir` is explicit. Managed SQLite settings can override this. [Session storage #34337](https://github.com/openai/codex/issues/34337) concerns persistent history, which this wrapper preserves.
