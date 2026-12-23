#!/usr/bin/env bash
# sandbox.sh SESSION AGENT COMMAND
# PreToolUse passes the command as one argument. Refuse a command outside its session.
set -euo pipefail
# outermost DIR: the outermost git work tree holding DIR, climbing out of submodules; without one, the nearest
# folder at or above DIR holding .git/saddler, as the hooks make it in a folder without git; empty when neither
outermost() {
    local TOP UP DIR
    if TOP=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null); then
        while UP=$(git -C "$TOP" rev-parse --show-superproject-working-tree 2>/dev/null) && [ -n "$UP" ]; do
            TOP=$UP
        done
        printf '%s' "$TOP"
        return 0
    fi
    DIR=$(readlink -f "$1") || return 0
    while [ -n "$DIR" ] && [ "$DIR" != / ]; do
        if [ -d "$DIR/.git/saddler" ]; then
            printf '%s' "$DIR"
            return 0
        fi
        DIR=${DIR%/*}
    done
    return 0
}
: "${HOME:=$(getent passwd "$UID" | cut -d: -f6)}"
HERE=$(dirname "$(readlink -f "$0")")
SESSION=$1 AGENT=$2 RUN=$3
PROJ_FOLDER=$(outermost "$PWD")
if [[ ! $SESSION =~ ^[A-Za-z0-9_-]+$ || -z $PROJ_FOLDER || ! -d "$PROJ_FOLDER/.git/saddler/session-$SESSION" ]]; then
    echo "sandbox.sh: no session folder for $SESSION in $PWD" >&2
    exit 1
fi
NAME=session-$SESSION
if [ -n "$AGENT" ]; then NAME=$NAME-agent-$AGENT; fi
exec "$HERE/forkshell.sh" "$NAME" -- bash -c -- "$RUN"
