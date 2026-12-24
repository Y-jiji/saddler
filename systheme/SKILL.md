---
name: systheme
description: Make the Codex CLI follow system light and dark appearance through the terminal. Use for automatic day/night switching or troubleshooting fixed Codex terminal colors. Excludes the desktop app, editor themes and web UI design.
---

# System theme

Use the terminal background as the signal for Codex's adaptive syntax highlighting.
Keep the user's desktop appearance schedule and existing palette choices.

## Inspect

1. Identify the terminal from TERM_PROGRAM and TERM. Check for tmux, SSH or a sandbox that obscures the host terminal. Never infer the user's terminal colors from an agent's captured output.
2. Inspect only relevant settings in the active terminal config and in
   `${CODEX_HOME:-$HOME/.codex}/config.toml`. Check project overrides and launch arguments for `tui.theme`. Avoid printing unrelated config or secrets.
3. If the user asked for diagnosis only, report which layer fixes the colors and stop.

## Configure

- For Ghostty, inspect the active config under `${XDG_CONFIG_HOME:-$HOME/.config}/ghostty/` including config.ghostty, legacy config and included files. Preserve an existing working light/dark pair. For a fixed theme, use `ghostty +list-themes` to find its matching variant and set one entry such as `theme = light:Rose Pine Dawn,dark:Rose Pine` after verifying both names. Check for explicit background or foreground overrides. Resolve conflicting settings with the user if their intended colors are unclear.
- For another terminal, verify its native system appearance setting in its documentation. If the host terminal is inaccessible or lacks automatic switching, state the limitation.
- In Codex, remove only the active `theme` key under `[tui]` or its dotted equivalent. Leave the key absent for adaptive selection. Avoid setting a literal `auto` theme. Preserve other keys, comments, file permissions and symlinks. Respect project and managed configuration boundaries. Report any remaining higher priority override.
- Skip unchanged files. Keep a private backup before editing and report its path. Avoid adding shell hooks, timers or background processes.

## Verify

Parse the TOML before and after editing and compare the results with only the intended key removed. For changed Ghostty settings run `ghostty +validate-config` and reload the configuration. Restore the affected backup if validation fails.
Check a fresh interactive Codex session in each appearance using the same highlighted code sample. If a running session keeps old colors, restart Codex and check again. Leave the desktop in its original mode. Report any untested modes or host actions still needed.

See the [Codex configuration reference](https://developers.openai.com/codex/config-reference/), [adaptive theme selection](https://github.com/openai/codex/blob/main/codex-rs/tui/src/render/highlight.rs) and [Ghostty theme settings](https://ghostty.org/docs/config/reference#theme).
