#!/usr/bin/env bash
## @object View folder registration
##   @folder[in,out] folder
##     git/           private Git repository
##     fork/ work/    overlay upper and work directories
##     display        holder display and launch context
##   @file[in,out] registration
##     holder PID, generation, branch, owner PID and holder birth time
##   @exit 1 refused, 2 invalid arguments, 3 absent, or executed command status

## @fn create repository branch base generation owner
##   Construct private Git state or validate a compatible view.
##   @folder[in] repository shared Git directory
##   @process[in] owner controlling process
view/create() {
    local M FRESH
    local -a MODULES=()
    local -A WORKTREE=() TIPS=() BASES=() MODULEOF=()
    [[ $1 == "$REAL_GIT" && $2 == "$BRANCH" && $4 =~ ^[0-9]+$ ]] || return 2
    [[ $5 =~ ^[1-9][0-9]*$ && -d /proc/$5 ]] || return 2
    [[ $(readlink "$REAL_GIT/alt") == . && $3 == "$(cat "$LOCK_FOLDER/base")" ]] || return 1
    [[ $4 == "$(cat "$LOCK_FOLDER/generation")" && refs/heads/$BRANCH != "$(defaultbranch)" ]] || return 1
    exec 195>>"$LOCK_FILE" && flock 195 || return 1
    if [[ -s $LOCK_FILE ]]; then
        local seen name owner
        read -r _ seen name owner _ < "$LOCK_FILE" || return 1
        [[ $name == "$BRANCH" && $seen == "$4" ]] || return 1
        if [[ -f $PRIVATE/HEAD ]]; then
            [[ $owner == "$5" && -d $FORK_FOLDER/fork && -d $FORK_FOLDER/work ]]
            return
        fi
    fi
    forkshell/prepare || return 1
    printf -- '- %s %s %s\n' "$4" "$BRANCH" "$5" > "$LOCK_FILE"
}

## @fn execute project whitelist cwd command...
##   Acquire the holder through its constructor and forward the command.
##   @folder[in] project shared working tree
##   @file[in] whitelist filesystem policy
##   @stdin forwarded to command
##   @stdout forwarded from command
view/execute() {
    local owner generation
    [[ $1 == "$PROJ_FOLDER" ]] || return 2
    exec 189<"$LOCK_FOLDER/gate" && flock -ns 189 || return 1
    [[ ! -e $LOCK_FOLDER/checkpointing ]] || return 1
    read -r _ generation _ owner _ < "$LOCK_FILE" || return 1
    [[ $generation == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    "$HERE/holder.sh" create "$LOCK_FILE" "$FORK_FOLDER/display" "$1" "$FORK_FOLDER" "$owner" "$2" || return
    "$HERE/holder.sh" execute "$LOCK_FILE" "$FORK_FOLDER/display" "${@:3}"
}

## @fn publish repository base generation
##   Publish private commits only for the supplied base and generation.
##   @folder[in,out] repository shared Git directory
view/publish() {
    local seen tip
    [[ $1 == "$REAL_GIT" ]] || return 2
    exec 189<"$LOCK_FOLDER/gate" && flock -ns 189 || return 1
    [[ ! -e $LOCK_FOLDER/checkpointing ]] || return 1
    read -r _ seen _ < "$LOCK_FILE" || return 1
    [[ $seen == "$3" && $3 == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    [[ $2 == "$(cat "$LOCK_FOLDER/base")" ]] || return 1
    tip=$(gitdir "$PRIVATE" rev-parse --verify "refs/heads/$BRANCH") || return 1
    env -C "$PROJ_FOLDER" "$HERE/publish.sh" "$BRANCH" 189<&- || return 1
    [[ $(gitdir "$REAL_GIT" rev-parse --verify "refs/heads/$BRANCH") == "$tip" ]]
}

## @fn delete
##   Stop the holder and remove only the registered private view.
view/delete() {
    [[ -e $LOCK_FILE || -e $FORK_FOLDER ]] || return 0
    [[ -f $LOCK_FILE ]] || return 1
    exec 195<"$LOCK_FILE" && flock 195 || return 1
    if [[ -s $LOCK_FILE ]]; then
        "$HERE/holder.sh" delete "$LOCK_FILE" "$FORK_FOLDER/display" || return 1
    elif [[ -e $FORK_FOLDER ]]; then
        return 1
    fi
    if [[ -d $FORK_FOLDER ]]; then
        chmod -R u+rwX -- "$FORK_FOLDER" || return 1
        rm -rf -- "$FORK_FOLDER" || return 1
    fi
    unlink "$LOCK_FILE"
}

HERE=$(dirname "$(readlink -f "$0")")
source "$HERE/forkshell.sh" --objects || exit 1
[[ $# -ge 3 && $2 == /*/.git/saddler/view/* ]] || exit 2
FORK_FOLDER=$2
PRIVATE=$2/git
LOCK_FILE=$3
BRANCH=${2##*/}
PROJ_FOLDER=${2%/.git/saddler/view/*}
REAL_GIT=$PROJ_FOLDER/.git
LOCK_FOLDER=$REAL_GIT/saddler/lock
[[ $BRANCH =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ && $BRANCH != HEAD ]] || exit 2
git check-ref-format "refs/heads/$BRANCH" || exit 2
[[ $2 == "$REAL_GIT/saddler/view/$BRANCH" && $3 == "$LOCK_FOLDER/view/$BRANCH" ]] || exit 2
[[ $(realpath -m -- "$2") == "$2" && $(realpath -m -- "$3") == "$3" && ! -L $PRIVATE ]] || exit 1
case $1:$# in
    create:8) view/create "${@:4}"; exit ;;
    delete:3) view/delete; exit ;;
    publish:6|execute:*) ;;
    *) exit 2 ;;
esac
[[ -s $LOCK_FILE && -f $PRIVATE/HEAD ]] || exit 3
[[ $1 != execute || $# -ge 7 ]] || exit 2
"view/$1" "${@:4}"
