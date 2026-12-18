#!/usr/bin/env bash
# install.sh [NAME...]
# Install every folder holding a SKILL.md as a personal Claude Code skill
# (hard copy, no symlink), or only the skills named by their SKILL.md name;
# a named skill is overwritten without asking.
# NAME sys, or a run without NAME, installs SYSTEM.md as ~/.claude/SYSTEM.md.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"

# the skills by name; an unknown NAME installs nothing
NAMES=()
declare -A DIRS=() WANT=()
for SKILL in "$SRC"/*/SKILL.md; do
    NAME="$(sed -n '/^---$/,/^---$/{s/^name:[[:space:]]*//p}' "$SKILL" | head -1)"
    [ -n "$NAME" ] || { echo "no 'name' in $SKILL frontmatter" >&2; exit 1; }
    NAMES+=("$NAME")
    DIRS[$NAME]="$(dirname "$SKILL")"
done
for NAME in "$@"; do
    [ -n "${DIRS[$NAME]:-}" ] || [ "$NAME" = sys ] || { echo "install.sh: no skill named $NAME" >&2; exit 1; }
    WANT[$NAME]=1
done
ALL=$#
picked() { [ "$ALL" -eq 0 ] || [ -n "${WANT[$1]:-}" ]; }

# skills saddler no longer ships, left behind by an earlier install
rm -rf "$SKILLS/mathguide"
rm -rf "$SKILLS/optimize"
rm -rf "$SKILLS/evalguide"
rm -rf "$SKILLS/codeguide"
rm -rf "$SKILLS/fileguard"
rm -rf "$SKILLS/ui"
rm -rf "$SKILLS/production"

# SYSTEM.md to ~/.claude, on NAME sys or a run without NAME; the previous one kept as SYSTEM.md.old when it differs
if picked sys; then
    mkdir -p "$HOME/.claude"
    if [ -e "$HOME/.claude/SYSTEM.md" ] && ! cmp -s "$SRC/SYSTEM.md" "$HOME/.claude/SYSTEM.md"; then
        cp "$HOME/.claude/SYSTEM.md" "$HOME/.claude/SYSTEM.md.old"
        echo "kept the previous SYSTEM.md as $HOME/.claude/SYSTEM.md.old"
    fi
    cp "$SRC/SYSTEM.md" "$HOME/.claude/SYSTEM.md"
    echo "installed SYSTEM.md -> $HOME/.claude/SYSTEM.md"
fi

# forkify's shell scripts and registry, which run outside the project, and forkshell in ~/.bashrc;
# the registry is replaced, the previous one kept as whitelist.txt.old when it differs
if picked forkify; then
    SADDLER="$HOME/.claude/saddler"
    BOX="$HOME/.claude/sandbox"
    mkdir -p "$SADDLER" "$BOX"
    for NAME in sandbox whitelist publish requestcheckpoint forkshell statusline; do
        install -m 755 "$SRC/forkify/$NAME.sh" "$SADDLER/$NAME.sh"
    done
    rm -f "$SADDLER/gitlock.sh" "$SADDLER/gitwrap.sh" "$SADDLER/overlayowner.sh" "$SADDLER/overlayfork.sh" "$SADDLER/checkpoint.sh" "$SADDLER/allowlist.sh"
    if [ -e "$BOX/whitelist.txt" ] && ! cmp -s "$SRC/forkify/whitelist.txt" "$BOX/whitelist.txt"; then
        cp "$BOX/whitelist.txt" "$BOX/whitelist.txt.old"
        echo "kept the previous whitelist as $BOX/whitelist.txt.old"
    fi
    cp "$SRC/forkify/whitelist.txt" "$BOX/whitelist.txt"
    echo "installed forkify scripts -> $SADDLER"

    # forkshell in ~/.bashrc, as one marked block replaced on every run; writing through the path keeps a symlink
    BASHRC="$HOME/.bashrc"
    BEGIN='#>>>>>>>>>>>>>># saddler'
    END='#<<<<<<<<<<<<<<# saddler'
    TMP=$(mktemp)
    if [ -e "$BASHRC" ]; then
        awk -v b="$BEGIN" -v e="$END" '$0 == b { skip = 1; next } $0 == e { skip = 0; next } !skip' "$BASHRC" > "$TMP"
    fi
    printf '%s\n' "$BEGIN" 'forkshell() { "$HOME/.claude/saddler/forkshell.sh" "$@"; }' "$END" >> "$TMP"
    cat "$TMP" > "$BASHRC"
    rm -f "$TMP"
    echo "registered forkshell in $BASHRC"
fi

for NAME in "${NAMES[@]}"; do
    picked "$NAME" || continue
    DEST="$SKILLS/$NAME"

    if [ -e "$DEST" ]; then
        if [ "$ALL" -eq 0 ]; then
            printf 'overwrite %s? [y/N] ' "$DEST"
            read -r reply || reply=
            case "$reply" in [yY]*) ;; *) echo "skipped $NAME"; continue;; esac
        fi
        rm -rf "$DEST"
    fi

    mkdir -p "$DEST"
    tar -C "${DIRS[$NAME]}" --exclude='__pycache__' -cf - . | tar -C "$DEST" -xf -
    echo "installed $NAME -> $DEST"
done
