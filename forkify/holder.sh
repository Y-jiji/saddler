#!/usr/bin/env bash
## @object Holder registration display
##   @file[in,out] registration
##     PID and birth time. Preserve generation, branch and owner.
##   @file[in,out] display
##     X display number and absolute whitelist path, one per line
##   @process[in,out] recorded namespace holder and its descendants
##   @exit 1 refused, 2 invalid arguments, 3 absent, or command status

## @fn create project view owner whitelist
##   Construct a holder or validate an existing holder for this view.
##   @folder[in] project overlay lower directory
##   @folder[in,out] view private Git and overlay storage
##   @process[in] owner controlling process
##   @file[in] whitelist filesystem policy
holder/create() {
    local M FRESH='' base
    local -a MODULES=()
    local -A WORKTREE=() TIPS=() BASES=() MODULEOF=()
    [[ $1 == "$PROJ_FOLDER" && $2 == "$FORK_FOLDER" && $3 == "$CODEX_PID" ]] || return 2
    [[ $4 == /* && $4 != *$'\n'* && -f $4 && -r $4 ]] || return 2
    [[ -d /proc/$3 && -f $PRIVATE/HEAD && -d $2/fork && -d $2/work ]] || return 1
    [[ $GENERATION == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    if [[ $LIVE ]]; then
        [[ $POLICY == "$4" ]]
        return
    fi
    base=$(cat "$LOCK_FOLDER/base") || return 1
    if [[ ! -f $PRIVATE/index ]]; then
        FRESH=1
        survey "$PRIVATE"
        [[ -n ${TIPS[.]} ]] || return 1
        for M in "${MODULES[@]}"; do
            BASES[$M]=$(gitdir "$REAL_GIT/$M" rev-parse -q --verify HEAD)
        done
    fi
    forkshell/start "$base" || return 1
    [[ -s $DISPLAY_FILE ]] || printf '\n' > "$DISPLAY_FILE" || return 1
    printf '%s\n' "$4" >> "$DISPLAY_FILE"
}

## @fn execute cwd command...
##   Forward command streams and status. A dead holder returns 3.
holder/execute() {
    local rc=0
    local -a RUN=("${@:2}")
    [[ $LIVE ]] || return 3
    [[ $1 == /* && $POLICY == /* && -f $POLICY ]] || return 1
    flock -u 195 || return 1
    forkshell/execute "$1" "$POLICY"
    return "$rc"
}

## @fn delete
##   Stop only the recorded process and preserve the view registration.
holder/delete() {
    local i
    if [[ $LIVE ]]; then
        kill -KILL "$HOLDER" 2>/dev/null || [[ $(starttime "$HOLDER") != "$BORN" ]] || return 1
        for ((i=0; i<500; i++)); do
            [[ $(starttime "$HOLDER") == "$BORN" ]] || break
            sleep 0.01
        done
        [[ $(starttime "$HOLDER") != "$BORN" ]] || return 1
    fi
    printf -- '- %s %s %s\n' "$GENERATION" "$BRANCH" "$CODEX_PID" > "$LOCK_FILE" || return 1
    rm -f -- "$DISPLAY_FILE"
}

HERE=$(dirname "$(readlink -f "$0")")
source "$HERE/forkshell.sh" --objects || exit 1
case $1:$# in
    create:7|delete:3) ;;
    execute:*) [[ $# -ge 5 ]] || exit 2 ;;
    *) exit 2 ;;
esac
LOCK_FILE=$2
DISPLAY_FILE=$3
[[ $2 == /*/.git/saddler/lock/view/* ]] || exit 2
PROJ_FOLDER=${2%/.git/saddler/lock/view/*}
REAL_GIT=$PROJ_FOLDER/.git
LOCK_FOLDER=$REAL_GIT/saddler/lock
FORK_FOLDER=$REAL_GIT/saddler/view/${2##*/}
PRIVATE=$FORK_FOLDER/git
[[ ${2##*/} =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ && ${2##*/} != HEAD ]] || exit 2
[[ $3 == "$FORK_FOLDER/display" && $2 == "$LOCK_FOLDER/view/${2##*/}" ]] || exit 2
[[ $(realpath -m -- "$2") == "$2" && $(realpath -m -- "$3") == "$3" ]] || exit 1
if [[ ! -s $LOCK_FILE ]]; then
    [[ $1 == delete ]] && exit 0
    exit 3
fi
if [[ ! /proc/$$/fd/195 -ef $LOCK_FILE ]]; then exec 195<"$LOCK_FILE" || exit 1; fi
flock 195 || exit 1
read -r HOLDER GENERATION BRANCH CODEX_PID BORN < "$LOCK_FILE" || exit 1
[[ $BRANCH == "${2##*/}" && $CODEX_PID =~ ^[1-9][0-9]*$ && $GENERATION =~ ^[0-9]+$ ]] || exit 1
LIVE=''
if [[ $HOLDER =~ ^[1-9][0-9]*$ && $BORN =~ ^[0-9]+$ && $(starttime "$HOLDER") == "$BORN" ]]; then
    [[ /proc/$HOLDER/root$PROJ_FOLDER/.git -ef $PRIVATE ]] || exit 1
    LIVE=1
fi
POLICY=''
if [[ -f $DISPLAY_FILE ]]; then POLICY=$(sed -n '2p' "$DISPLAY_FILE"); fi
"holder/$1" "${@:4}"
