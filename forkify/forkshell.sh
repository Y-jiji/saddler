#!/usr/bin/env bash
# forkshell.sh NAME [-- COMMAND...] | forkshell.sh NAME delete
# COMMAND, or an interactive bash when -- or COMMAND is missing, on the view of branch NAME, the name used as is
# for the branch, the folder .git/saddler/view/NAME and the registration .git/saddler/lock/view/NAME. A NAME
# starting with session- is a Codex thread's view: session-THREAD, including for a subagent.
# Any other NAME is a person's view, of that branch if it exists, else
# of a new one from the base; the default branch is refused. CODEX_PID is the Codex process, default the parent;
# the project is the one holding the current folder.
# SADDLER_PREEMPT_WAIT defaults to 60 seconds.
# Forward command streams and exit status. Publish commits on exit and honor checkpoint requests.
# Delete removes the view and its branches. Interactive shells source this file for their prompt.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then
    if [ -f ~/.bashrc ]; then . ~/.bashrc; fi
    PS1="(fork ${SADDLER_VIEW:-}) ${PS1:-\$ }"
    return
fi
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

HERE=$(dirname "$(readlink -f "$0")")
source "$HERE/project.sh" || exit 1
export CODEX_PID=${CODEX_PID:-$PPID}
NAME=${1:-}
PROJ_FOLDER=$(outermost "$PWD")
DELETE=''
BAD=''
RUN=()
ARGS=("${@:2}")
for ((I = 0; I < ${#ARGS[@]}; I++)); do
    case ${ARGS[I]} in
        --) RUN=("${ARGS[@]:I+1}"); break ;;
        delete) DELETE=1 ;;
        *) BAD=${ARGS[I]}; break ;;
    esac
done
if [ -n "$DELETE" ] && [ ${#RUN[@]} -gt 0 ]; then BAD=--; fi
if [ ${#RUN[@]} -eq 0 ]; then RUN=(bash --init-file "$HERE/forkshell.sh" -i); fi
if [[ -n $BAD || ! $NAME =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ || $NAME == *.lock || $NAME == *..* ||
      $NAME == HEAD ]]; then
    echo "usage: forkshell.sh NAME [-- COMMAND...] | NAME delete, NAME of letters, digits and _ @ . -" >&2
    exit 1
fi
if [ -z "$PROJ_FOLDER" ]; then echo "forkshell.sh: $PWD is in no project" >&2; exit 1; fi

if [[ $DELETE && -n ${SADDLER_VIEW:-} ]]; then
    echo "forkshell.sh: delete runs outside a view, not in $SADDLER_VIEW" >&2
    exit 1
fi
export SADDLER_VIEW=$NAME
policy=$HOME/.codex/sandbox/whitelist.txt
wait=${SADDLER_PREEMPT_WAIT:-60}
if ! git -C "$PROJ_FOLDER" rev-parse --verify -q HEAD >/dev/null 2>&1; then
    [[ ! $DELETE ]] || exit 1
    if [[ $NAME != session-* ]]; then exec "${RUN[@]}"; fi
    exec "$HERE/whitelist.sh" "$policy" <(printf 'rw %s\nguard %s\n' "$PROJ_FOLDER" "$PROJ_FOLDER") \
        -- --unshare-pid --die-with-parent --chdir "$PWD" -- "${RUN[@]}"
fi
project/bind "$PROJ_FOLDER" || exit 1
if [[ $DELETE ]]; then
    project/drop "$NAME" "$wait"
    exit
fi
project/create || exit 1
project/run "$NAME" "$CODEX_PID" "$policy" "$PWD" "$wait" "${RUN[@]}"
