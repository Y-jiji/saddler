#!/usr/bin/env bash
## @object View folder registration
##   @folder[in,out] folder
##     git/           private Git repository
##     fork/ work/    overlay upper and work directories
##     display        holder display and launch context
##   @file[in,out] registration
##     holder PID, generation, branch, owner PID and holder birth time
##   @exit 1 refused, 2 invalid arguments, 3 absent, or executed command status

HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
source "$HERE/holder.sh" || exit 1

## @fn gitdir directory args...
##   Run Git outside a mounted worktree.
gitdir() {
    git -C / --git-dir="$1" --work-tree=/ "${@:2}"
}
## @fn defaultbranch repository
##   @stdout fully qualified default branch or HEAD
defaultbranch() {
    local REAL_GIT=$1 NAME
    NAME=$(gitdir "$REAL_GIT" symbolic-ref -q refs/remotes/origin/HEAD) || NAME=''
    for NAME in "${NAME#refs/remotes/origin/}" main master; do
        if [ -n "$NAME" ] && gitdir "$REAL_GIT" rev-parse --verify -q "refs/heads/$NAME" > /dev/null; then
            echo "refs/heads/$NAME"
            return
        fi
    done
    echo HEAD
}
## @fn view/survey gitdir
##   @var[out] MODULES WORKTREE TIPS MODULEOF
##   Fall back to the parent commit when a submodule has no matching branch.
view/survey() {
    local M PARENT PARENTGIT TIP REL
    mapfile -t MODULES < <(modules "$1/modules" modules/)
    WORKTREE[.]=$PROJ_FOLDER
    TIPS[.]=$(gitdir "$1" rev-parse -q --verify "refs/heads/$BRANCH^{commit}" 2>/dev/null)
    for M in "${MODULES[@]}"; do
        REL=$(gitdir "$1/$M" config core.worktree 2>/dev/null) || continue
        WORKTREE[$M]=$(realpath -m "$REAL_GIT/$M/$REL")
        MODULEOF[${WORKTREE[$M]}]=$M
        PARENT=. PARENTGIT=$1
        if [[ $M == */modules/* ]]; then PARENT=${M%/modules/*} PARENTGIT=$1/${M%/modules/*}; fi
        TIP=$(gitdir "$1/$M" rev-parse -q --verify "refs/heads/$BRANCH^{commit}" 2>/dev/null) || TIP=''
        if [ -z "$TIP" ] && [ -n "${TIPS[$PARENT]:-}" ]; then
            REL=${WORKTREE[$M]#"${WORKTREE[$PARENT]}"/}
            TIP=$(gitdir "$PARENTGIT" ls-tree "${TIPS[$PARENT]}" -- "$REL" 2>/dev/null | awk '$1 == "160000" { print $3 }')
        fi
        TIPS[$M]=$TIP
    done
}
## @fn view/privatize module build tip
##   Set core.bare and core.worktree directly in the private submodule configuration.
view/privatize() {
    local OWN=$2/$1
    git init -q --bare --template= --object-format="$(gitdir "$REAL_GIT/$1" rev-parse --show-object-format)" "$OWN" &&
        gitdir "$OWN" config core.bare false &&
        gitdir "$OWN" config core.worktree "$(gitdir "$REAL_GIT/$1" config core.worktree)" &&
        gitdir "$OWN" symbolic-ref HEAD "refs/heads/$BRANCH" &&
        gitdir "$OWN" config include.path "$REAL_GIT/alt/$1/config" &&
        gitdir "$OWN" config gc.auto 0 &&
        mkdir -p "$OWN/refs/remotes/saddler" "$OWN/objects/info" &&
        printf '%s\n' "$REAL_GIT/alt/$1/objects" > "$OWN/objects/info/alternates" &&
        { [ -z "$3" ] || gitdir "$OWN" update-ref "refs/heads/$BRANCH" "$3"; }
}
## @fn view/prepare
##   Populate the private Git directory and checkout tables.
view/prepare() {
    local M DEFAULT BUILD FAILED base
    if [ ! -e "$PRIVATE/HEAD" ]; then
        view/survey "$REAL_GIT"
        if [ -z "${TIPS[.]}" ]; then
            echo "forkshell.sh: there is no branch $BRANCH" >&2
            return 1
        fi
        for M in "${MODULES[@]}"; do
            base=$(gitdir "$REAL_GIT/$M" rev-parse -q --verify HEAD)
            if [ -z "${TIPS[$M]}" ] || ! gitdir "$REAL_GIT/$M" cat-file -e "${TIPS[$M]}^{commit}" 2>/dev/null; then
                TIPS[$M]=$base
            fi
        done
        DEFAULT=$(defaultbranch "$REAL_GIT")
        mkdir -p "$FORK_FOLDER/fork" "$FORK_FOLDER/work" || return 1
        BUILD=$(mktemp -d "$FORK_FOLDER/git.XXXXXX") || return 1
        FAILED=''
        if ! { git init -q --template= --object-format="$(gitdir "$REAL_GIT" rev-parse --show-object-format)" "$BUILD" &&
               gitdir "$BUILD/.git" symbolic-ref HEAD "refs/heads/$BRANCH" &&
               gitdir "$BUILD/.git" config include.path "$REAL_GIT/alt/config" &&
               gitdir "$BUILD/.git" config gc.auto 0 &&
               { [[ $BRANCH != session-* ]] || {
                     gitdir "$BUILD/.git" config core.sparseCheckout true &&
                     gitdir "$BUILD/.git" config core.sparseCheckoutCone false &&
                     gitdir "$BUILD/.git" config sparse.expectFilesOutsideOfPatterns true &&
                     mkdir -p "$BUILD/.git/info" && printf '/*\n!.codex/\n!.agents/\n' > "$BUILD/.git/info/sparse-checkout"; }; } &&
               gitdir "$BUILD/.git" config alias.checkpoint "!$HERE/requestcheckpoint.sh ${DEFAULT#refs/heads/}" &&
               mkdir -p "$BUILD/.git/refs/remotes/saddler" "$BUILD/.git/objects/info" &&
               printf '%s\n' "$REAL_GIT/alt/objects" > "$BUILD/.git/objects/info/alternates" &&
               gitdir "$BUILD/.git" update-ref "refs/heads/$BRANCH" "${TIPS[.]}"; }; then
            FAILED=1
        fi
        for M in "${MODULES[@]}"; do
            if [ -z "$FAILED" ] && [ -n "${WORKTREE[$M]:-}" ] && ! view/privatize "$M" "$BUILD/.git" "${TIPS[$M]}"; then FAILED=1; fi
        done
        if [ -n "$FAILED" ] || ! mv -T "$BUILD/.git" "$PRIVATE"; then
            rm -rf "$BUILD"
            echo "forkshell.sh: cannot build the .git view of $BRANCH" >&2
            return 1
        fi
        rm -rf "$BUILD"
    fi
}

## @fn create repository branch base generation owner
##   Construct private Git state or validate a compatible view.
##   @folder[in] repository shared Git directory
##   @process[in] owner controlling process
view/create() {
    local -a MODULES=()
    local -A WORKTREE=() TIPS=() MODULEOF=()
    [[ $4 =~ ^[0-9]+$ ]] || return 2
    [[ $(readlink "$REAL_GIT/alt") == . && $3 == "$(cat "$LOCK_FOLDER/base")" ]] || return 1
    [[ $4 == "$(cat "$LOCK_FOLDER/generation")" && refs/heads/$BRANCH != "$(defaultbranch "$REAL_GIT")" ]] || return 1
    if [[ -s $LOCK_FILE ]]; then
        local seen name owner
        read -r _ seen name owner _ < "$LOCK_FILE" || return 1
        [[ $name == "$BRANCH" ]] || return 1
        if [[ $seen != "$4" ]]; then
            echo "forkshell.sh: a checkpoint reset this agent to its branch $BRANCH, uncommitted work is gone" >&2
            view/discard || return 1
        fi
        if [[ -f $PRIVATE/HEAD ]]; then
            if [[ ! -d /proc/$owner ]]; then
                view/stop || return 1
                printf -- '- %s %s %s\n' "$4" "$BRANCH" "$5" > "$LOCK_FILE" || return 1
            fi
            [[ -d $FORK_FOLDER/fork && -d $FORK_FOLDER/work ]]
            return
        fi
    fi
    view/prepare || return 1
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
    [[ ! -e $LOCK_FOLDER/checkpointing ]] || return 1
    read -r _ generation _ owner _ < "$LOCK_FILE" || return 1
    [[ $generation == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    holder/main create "$LOCK_FILE" "$FORK_FOLDER/display" "$1" "$FORK_FOLDER" "$owner" "$2" || return
    holder/main execute "$LOCK_FILE" "$FORK_FOLDER/display" "${@:3}"
}

## @fn view/newmodule module
##   Import only the worktree and origin when creating the shared Git directory.
view/newmodule() {
    local OWN=$PRIVATE/$1 REL URL
    REL=$(gitdir "$OWN" config core.worktree) || return 1
    case $(realpath -m "$REAL_GIT/$1/$REL") in "$PROJ_FOLDER"/*) ;; *) return 1 ;; esac
    URL=$(gitdir "$OWN" config remote.origin.url) || URL=''
    git init -q --bare --template= --object-format="$(gitdir "$OWN" rev-parse --show-object-format)" "$REAL_GIT/$1" &&
        gitdir "$REAL_GIT/$1" config core.bare false &&
        gitdir "$REAL_GIT/$1" config core.worktree "$REL" &&
        gitdir "$REAL_GIT/$1" config gc.pruneExpire never &&
        gitdir "$REAL_GIT/$1" config gc.packRefs false &&
        { [ -z "$URL" ] || gitdir "$REAL_GIT/$1" config remote.origin.url "$URL"; }
}
## @fn view/publishrepo real private tip worktree base [default]
##   Validate ancestry and submodule pointers. Transfer objects before updating the ref.
##   @var[in] MODULEOF maps worktrees to submodule Git directories
view/publishrepo() {
    local REAL=$1 OWN=$2 TIP=$3 WT=$4 BASE=$5 DEFAULT=${6:-} OLD KEEP LINE META SUB REASON=''
    local -A BEFORE=()
    OLD=$(gitdir "$REAL" rev-parse -q --verify "refs/heads/$BRANCH")
    if [ -n "$TIP" ] && [ "$TIP" != "$OLD" ]; then
        if [ -n "$DEFAULT" ] && [ -n "$OLD" ] && [ "$DEFAULT" != HEAD ]; then
            for KEEP in $(gitdir "$REAL" merge-base --all "$OLD" "$DEFAULT"); do
                if ! GIT_ALTERNATE_OBJECT_DIRECTORIES=$OWN/objects gitdir "$REAL" merge-base --is-ancestor "$KEEP" "$TIP"; then
                    REASON="it drops commits ${DEFAULT#refs/heads/} has; rebase onto saddler/${DEFAULT#refs/heads/}"
                fi
            done
        fi
        while IFS= read -r -d '' LINE; do
            META=${LINE%%$'\t'*}
            if [ "${META%% *}" = 160000 ]; then BEFORE[${LINE#*$'\t'}]=${META##* }; fi
        done < <(gitdir "$REAL" ls-tree -r -z "${OLD:-$BASE}" 2>/dev/null)
        while IFS= read -r -d '' LINE; do
            META=${LINE%%$'\t'*}
            if [ "${META%% *}" != 160000 ] || [ "${BEFORE[${LINE#*$'\t'}]:-}" = "${META##* }" ]; then continue; fi
            SUB=${MODULEOF[$(realpath -m "$WT/${LINE#*$'\t'}")]:-}
            if [ -n "$SUB" ] && ! gitdir "$REAL_GIT/$SUB" cat-file -e "${META##* }^{commit}" 2>/dev/null; then
                REASON="its pointer ${LINE#*$'\t'} names ${META##* }, which the real submodule lacks; commit it on $BRANCH there"
            fi
        done < <(GIT_ALTERNATE_OBJECT_DIRECTORIES=$OWN/objects gitdir "$REAL" ls-tree -r -z "$TIP" 2>/dev/null)
        if [ -n "$REASON" ]; then
            echo "view.sh: $BRANCH is not published in ${WT#"$PROJ_FOLDER"/}, $REASON" >&2
            return 1
        elif ! ( set -o pipefail
                 GIT_ALTERNATE_OBJECT_DIRECTORIES=$OWN/objects gitdir "$REAL" rev-list --objects "$TIP" --not --all |
                     cut -d' ' -f1 |
                     GIT_ALTERNATE_OBJECT_DIRECTORIES=$OWN/objects gitdir "$REAL" pack-objects --stdout -q |
                     gitdir "$REAL" unpack-objects -q --strict ) ||
             ! gitdir "$REAL" update-ref "refs/heads/$BRANCH" "$TIP" "$OLD"; then
            echo "view.sh: publishing $BRANCH in ${WT#"$PROJ_FOLDER"/} failed, the next command retries" >&2
            return 1
        fi
    fi
    if ! grep -qsF "$REAL_GIT/alt" "$OWN/objects/info/alternates"; then return 0; fi
    env -C "$OWN/objects" find . -mindepth 2 -maxdepth 2 -regextype posix-extended \
            -regex '\./[0-9a-f]{2}/[0-9a-f]{38,62}' -printf '%P\n' 2>/dev/null | tr -d / |
        gitdir "$REAL" cat-file --batch-check='%(objectname) %(objecttype)' |
        while read -r OID TYPE; do
            if [ "$TYPE" != missing ]; then rm -f "$OWN/objects/${OID:0:2}/${OID:2}"; fi
        done
}

## @fn view/publish repository base generation
##   Publish submodules deepest first, then the parent repository.
##   @folder[in,out] repository shared Git directory
view/publish() {
    local seen name I M
    local -a MODULES=()
    local -A WORKTREE=() TIPS=() MODULEOF=()
    [[ $1 == "$REAL_GIT" ]] || return 2
    read -r _ seen name _ < "$LOCK_FILE" || return 1
    [[ $name == "$BRANCH" && $seen == "$3" && $3 == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    [[ $2 == "$(cat "$LOCK_FOLDER/base")" ]] || return 1
    view/survey "$PRIVATE"
    for ((I = ${#MODULES[@]} - 1; I >= 0; I--)); do
        M=${MODULES[I]}
        [[ -n ${WORKTREE[$M]:-} && -n ${TIPS[$M]:-} ]] || continue
        if [[ ! -d $REAL_GIT/$M ]]; then view/newmodule "$M" || return 1; fi
        view/publishrepo "$REAL_GIT/$M" "$PRIVATE/$M" "${TIPS[$M]}" "${WORKTREE[$M]}" \
            "$(gitdir "$REAL_GIT/$M" rev-parse -q --verify HEAD)" || return 1
    done
    view/publishrepo "$REAL_GIT" "$PRIVATE" "${TIPS[.]}" "$PROJ_FOLDER" "$2" "$(defaultbranch "$REAL_GIT")"
}

## @fn view/status
##   @stdout mounted worktree status under the registration lock
view/status() {
    holder/main status "$LOCK_FILE" "$FORK_FOLDER/display"
}

## @fn view/stop
##   End a holder while keeping its registration for the next generation.
view/stop() {
    [[ -s $LOCK_FILE ]] || return 0
    holder/main delete "$LOCK_FILE" "$FORK_FOLDER/display"
}

## @fn view/discard
##   Remove private files while retaining the registration lock.
view/discard() {
    view/stop || return 1
    if [[ -d $FORK_FOLDER ]]; then
        chmod -R u+rwX -- "$FORK_FOLDER" || return 1
        rm -rf -- "$FORK_FOLDER" || return 1
    fi
}

## @fn view/delete
##   Remove a registered view and its holder.
view/delete() {
    [[ -s $LOCK_FILE || ! -e $FORK_FOLDER ]] || return 1
    view/discard && unlink "$LOCK_FILE"
}

## @fn view/main method folder registration args...
##   Bind and lock one view. The caller owns the shared or exclusive project gate.
view/main() {
    local FORK_FOLDER PRIVATE LOCK_FILE BRANCH PROJ_FOLDER REAL_GIT LOCK_FOLDER rc
    [[ $# -ge 3 && $2 == /*/.git/saddler/view/* ]] || return 2
    FORK_FOLDER=$2
    PRIVATE=$2/git
    LOCK_FILE=$3
    BRANCH=${2##*/}
    PROJ_FOLDER=${2%/.git/saddler/view/*}
    REAL_GIT=$PROJ_FOLDER/.git
    LOCK_FOLDER=$REAL_GIT/saddler/lock
    [[ $BRANCH =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ && $BRANCH != HEAD ]] || return 2
    git check-ref-format "refs/heads/$BRANCH" || return 2
    [[ $2 == "$REAL_GIT/saddler/view/$BRANCH" && $3 == "$LOCK_FOLDER/view/$BRANCH" ]] || return 2
    [[ $(realpath -m -- "$2") == "$2" && $(realpath -m -- "$3") == "$3" && ! -L $PRIVATE ]] || return 1
    case $1:$# in
        create:8) ;;
        delete:3) [[ -e $LOCK_FILE || -e $FORK_FOLDER ]] || return 0 ;;
        publish:6|execute:*|stop:3|discard:3|status:3) ;;
        *) return 2 ;;
    esac
    if [[ $1 == create ]]; then
        [[ $4 == "$REAL_GIT" && $5 == "$BRANCH" && $8 =~ ^[1-9][0-9]*$ && -d /proc/$8 ]] || return 2
        [[ -s $LOCK_FOLDER/base && -s $LOCK_FOLDER/generation ]] || return 3
        exec 195>>"$LOCK_FILE" || return 1
    else
        [[ -f $LOCK_FILE ]] || return 3
        exec 195<"$LOCK_FILE" || return 1
    fi
    flock 195 || return 1
    if [[ $1 == publish || $1 == execute || $1 == status ]]; then
        [[ -s $LOCK_FILE && -f $PRIVATE/HEAD ]] || { exec 195<&-; return 3; }
    fi
    "view/$1" "${@:4}"
    rc=$?
    if [[ $1 == create && $rc != 0 && ! -s $LOCK_FILE ]]; then unlink "$LOCK_FILE"; fi
    exec 195<&-
    return "$rc"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    [[ $1 == create || $1 == delete || $1 == publish || $1 == execute ]] || exit 2
    [[ $1 != execute || $# -ge 7 ]] || exit 2
    gate=${3%/view/*}/gate
    if [[ -e $gate ]]; then
        exec 189<"$gate" && flock -ns 189 || exit 1
    fi
    view/main "$@"
fi
