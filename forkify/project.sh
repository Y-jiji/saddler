#!/usr/bin/env bash
## @object Project folder
##   @folder[in,out] folder
##     .git/                     shared Git repository
##       alt                     link to the shared Git directory
##       saddler/lock/           base, generation, gate and checkpoint lock
##         request checkpointing pending checkpoint and recovery marker
##         view/                 view registrations
##       saddler/view/           private views
##       saddler/trash/          checkpoint staging
##     working tree              shared files updated by checkpoint
##   @exit 1 refused, 2 invalid arguments, 3 absent

## @fn create
##   Construct the project or validate its existing base.
project/create() {
    mkdir -p "$STATE_FOLDER/view" "$LOCK_FOLDER/view" || return 1
    [[ ! -e $REAL_GIT/alt && ! -L $REAL_GIT/alt ]] && ln -s . "$REAL_GIT/alt"
    [[ $(readlink "$REAL_GIT/alt") == . ]] || return 1
    : >> "$LOCK_FOLDER/gate" || return 1
    : >> "$LOCK_FOLDER/checkpoint" || return 1
    if [[ ! -s $LOCK_FOLDER/base ]]; then checkpoint || return 1; fi
    gitdir "$REAL_GIT" cat-file -e "$(cat "$LOCK_FOLDER/base")^{commit}" &&
        [[ $(cat "$LOCK_FOLDER/generation") =~ ^[0-9]+$ ]]
}

## @fn open name owner
##   Create or reopen the current generation's view.
##   @process[in] owner controlling process
project/open() {
    local name=$1 owner=$2 base generation registration folder seen
    [[ $owner =~ ^[1-9][0-9]*$ && -d /proc/$owner ]] || return 2
    [[ refs/heads/$name != "$(defaultbranch)" ]] || return 1
    exec 189<"$LOCK_FOLDER/gate" || return 1
    flock -ns 189 && [[ ! -e $LOCK_FOLDER/checkpointing ]] || return 1
    base=$(cat "$LOCK_FOLDER/base") || return 1
    generation=$(cat "$LOCK_FOLDER/generation") || return 1
    registration=$LOCK_FOLDER/view/$name
    folder=$STATE_FOLDER/view/$name
    if [[ -s $registration ]]; then
        read -r _ seen _ < "$registration" || return 1
        if [[ $seen != "$generation" ]]; then
            "$HERE/view.sh" delete "$folder" "$registration" || return 1
        fi
    fi
    if ! gitdir "$REAL_GIT" show-ref --verify --quiet "refs/heads/$name"; then
        gitdir "$REAL_GIT" update-ref "refs/heads/$name" "$base" "" || return 1
    fi
    "$HERE/view.sh" create "$folder" "$registration" "$REAL_GIT" "$name" "$base" "$generation" "$owner"
}

## @fn checkpoint name wait
##   Promote the requested published tip. Wait up to wait seconds for running commands.
project/checkpoint() {
    local SADDLER_PREEMPT_WAIT=$2
    [[ -s $LOCK_FOLDER/view/$1 && -s $STATE_FOLDER/view/$1/git/checkpoint ]] || return 1
    checkpoint "$LOCK_FOLDER/view/$1"
}

## @fn recover wait
##   Finish a pending checkpoint using the supplied preemption timeout.
project/recover() {
    local SADDLER_PREEMPT_WAIT=$1
    [[ ! -e $LOCK_FOLDER/checkpointing ]] || checkpoint
}

## @fn delete
##   Retire an idle project. Preserve the repository, working tree and session registrations.
project/delete() {
    [[ -e $LOCK_FOLDER/base ]] || return 0
    exec 190<"$LOCK_FOLDER/checkpoint" 189<"$LOCK_FOLDER/gate" || return 1
    flock -nx 190 && flock -nx 189 || return 1
    [[ ! -e $LOCK_FOLDER/checkpointing && ! -e $LOCK_FOLDER/request ]] || return 1
    local directory
    for directory in "$STATE_FOLDER/view" "$LOCK_FOLDER/view"; do
        [[ -d $directory && -z $(find "$directory" -mindepth 1 -maxdepth 1 -print -quit) ]] || return 1
    done
    rmdir -- "$STATE_FOLDER/view" "$LOCK_FOLDER/view" || return 1
    if [[ $(readlink "$REAL_GIT/alt") == . ]]; then unlink "$REAL_GIT/alt" || return 1; fi
    rm -f -- "$LOCK_FOLDER"/{base,generation,gate,checkpoint}
}

HERE=$(dirname "$(readlink -f "$0")")
source "$HERE/forkshell.sh" --objects || exit 1
[[ $# -ge 2 && -d $2/.git ]] || exit 2
PROJ_FOLDER=$(realpath -e -- "$2") || exit 2
REAL_GIT=$PROJ_FOLDER/.git
STATE_FOLDER=$REAL_GIT/saddler
LOCK_FOLDER=$STATE_FOLDER/lock
for path in "$REAL_GIT" "$STATE_FOLDER" "$STATE_FOLDER/view" "$LOCK_FOLDER" "$LOCK_FOLDER"/{view,base,generation,gate,checkpoint}; do
    [[ ! -L $path ]] || exit 1
done
case $1:$# in
    create:2) project/create; exit ;;
    delete:2) project/delete; exit ;;
    open:4|checkpoint:4)
        [[ $3 =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ && $3 != HEAD ]] &&
            git check-ref-format "refs/heads/$3" || exit 2 ;;
    recover:3) ;;
    *) exit 2 ;;
esac
[[ -s $LOCK_FOLDER/base ]] || exit 3
[[ $1 == open || ${!#} =~ ^[0-9]+$ ]] || exit 2
"project/$1" "${@:3}"
