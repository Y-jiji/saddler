#!/usr/bin/env bash
# Register the wrapper once. Keep the forkshell block and any unrelated shell settings.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEST="$HOME/.codex/saddler"
SKILL="${CODEX_SKILLS_DIR:-$HOME/.agents/skills}/codex-io"
BASHRC="$HOME/.bashrc"
BEGIN='#>>>>>>>>>>>>>># saddler codex-io'
END='#<<<<<<<<<<<<<<# saddler codex-io'
TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
if [ -e "$BASHRC" ]; then
    awk -v b="$BEGIN" -v e="$END" '
        $0 == b { if (skip) exit 1; skip = 1; next }
        $0 == e { if (!skip) exit 1; skip = 0; next }
        !skip
        END { if (skip) exit 1 }
    ' "$BASHRC" > "$TMP"
fi
printf '%s\n' "$BEGIN" 'codex() { "$HOME/.codex/saddler/codex-io.sh" "$@"; }' "$END" >> "$TMP"
bash -n "$TMP"
mkdir -p "$DEST" "$SKILL/agents"
if ! [ "$HERE" -ef "$SKILL" ]; then
    install -m 644 "$HERE/SKILL.md" "$HERE/verify.py" "$SKILL/"
    install -m 644 "$HERE/agents/openai.yaml" "$SKILL/agents/"
    install -m 755 "$HERE/install.sh" "$HERE/codex-io.sh" "$SKILL/"
fi
install -m 755 "$HERE/codex-io.sh" "$DEST/codex-io.sh"
echo "installed codex-io -> $SKILL"
cat "$TMP" > "$BASHRC"
echo "registered codex in $BASHRC"
