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

HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
source "$HERE/view.sh" || exit 1

## @fn submodules worktree commit
##   @stdout nested worktree paths and commit IDs separated by a tab
submodules() {
    local LINE META SUB
    git -C "$1" ls-tree -r -z "$2" 2>/dev/null | while IFS= read -r -d '' LINE; do
        META=${LINE%%$'\t'*}
        if [ "${META%% *}" != 160000 ]; then continue; fi
        SUB=$1/${LINE#*$'\t'}
        printf '%s\t%s\n' "$SUB" "${META##* }"
        if [ -e "$SUB/.git" ]; then submodules "$SUB" "${META##* }"; fi
    done
}
## @fn forkfolder name
##   @stdout private view folder
forkfolder() {
    echo "$STATE_FOLDER/view/$1"
}
## @fn rescue worktree
##   Preserve uncommitted tracked changes on a rescue branch.
rescue() {
    local INDEX TREE COMMIT NAME
    if [ -z "$(git -C "$1" status --porcelain --untracked-files=no --ignore-submodules)" ]; then return; fi
    INDEX=$(mktemp -u)
    printf -v NAME 'rescue-%(%Y%m%d-%H%M%S)T' -1
    if GIT_INDEX_FILE=$INDEX git -C "$1" read-tree HEAD &&
       GIT_INDEX_FILE=$INDEX git -C "$1" add -u &&
       TREE=$(GIT_INDEX_FILE=$INDEX git -C "$1" write-tree) &&
       COMMIT=$(git -C "$1" -c user.name=saddler -c user.email=saddler@localhost \
                    commit-tree "$TREE" -p HEAD -m "saddler: changes found in the real project") &&
       git -C "$1" update-ref "refs/heads/$NAME" "$COMMIT"; then
        echo "forkshell.sh: changes found in $1 are on branch $NAME" >&2
    fi
    rm -f "$INDEX"
}

## @fn killholders
##   Stop each registered view under its own lock.
killholders() {
    local file
    for file in "$LOCK_FOLDER"/view/*; do
        [[ -s $file ]] || continue
        view/main stop "$(forkfolder "${file##*/}")" "$file" || return 1
    done
}

## @fn project/initialize
##   Record the first clean base.
project/initialize() {
    if [ -n "$(git -C "$PROJ_FOLDER" status --porcelain --untracked-files=no)" ]; then
        echo "forkshell.sh: $PROJ_FOLDER has uncommitted changes to tracked files, commit or stash them first" >&2
        return 1
    fi
    if ! { git --git-dir="$REAL_GIT" config gc.pruneExpire never &&
           git --git-dir="$REAL_GIT" config gc.packRefs false &&
           git --git-dir="$REAL_GIT" rev-parse HEAD > "$LOCK_FOLDER/base.new" &&
           mv -f "$LOCK_FOLDER/base.new" "$LOCK_FOLDER/base"; }; then
        echo "forkshell.sh: cannot record the base of $PROJ_FOLDER" >&2
        return 1
    fi
    if [ ! -e "$LOCK_FOLDER/generation" ]; then echo 0 > "$LOCK_FOLDER/generation"; fi
}

## @fn project/request registration
##   Validate the tip and write the recovery record before stopping commands.
project/request() {
    local LOCK_FILE=$1 SEEN BRANCH FORK_FOLDER WANT TIP DEFAULT GENERATION REASON STATUS CHANGED
    read -r _ SEEN BRANCH _ < "$LOCK_FILE"
    FORK_FOLDER=$(forkfolder "$BRANCH")
    WANT=$(cat "$FORK_FOLDER/git/checkpoint" 2>/dev/null)
    rm -f "$FORK_FOLDER/git/checkpoint"
    TIP=$(git --git-dir="$REAL_GIT" rev-parse -q --verify "refs/heads/$BRANCH")
    DEFAULT=$(defaultbranch "$REAL_GIT")
    GENERATION=$(cat "$LOCK_FOLDER/generation" 2>/dev/null)
    GENERATION=${GENERATION:-0}
    REASON=''
    if [ "$SEEN" != "$GENERATION" ]; then
        REASON="another checkpoint ran first"
    elif [ -z "$WANT" ] || [ "$WANT" != "$TIP" ]; then
        REASON="HEAD is not the published tip of $BRANCH"
    elif [ "$DEFAULT" = HEAD ]; then
        REASON="the project has no default branch"
    elif ! git --git-dir="$REAL_GIT" merge-base --is-ancestor "$DEFAULT" "$TIP"; then
        REASON="${DEFAULT#refs/heads/} cannot fast-forward to $BRANCH"
    elif ! STATUS=$(view/main status "$FORK_FOLDER" "$LOCK_FILE"); then
        REASON="the agent's view is gone"
    elif [[ -n $STATUS ]]; then
        REASON="the working tree is not clean"
    elif [[ $BRANCH == session-* ]] &&
         CHANGED=$(git --git-dir="$REAL_GIT" diff --name-only "$DEFAULT" "$TIP" -- ':(glob)**/.codex' ':(glob)**/.codex/**' ':(glob)**/.agents' ':(glob)**/.agents/**' | head -n 1) &&
         [ -n "$CHANGED" ]; then
        REASON="it changes $CHANGED, and .codex and .agents are read-only to agents"
    fi
    if [ -n "$REASON" ]; then
        echo "forkshell.sh: no checkpoint, $REASON" >&2
        return 1
    fi
    printf '%s\n' "$TIP" "$DEFAULT" "$((GENERATION + 1))" "$FORK_FOLDER" > "$REQUEST.new" &&
        mv -f "$REQUEST.new" "$REQUEST" && touch "$MARKER" || return 1
}

## @fn project/freeze wait
##   Acquire the exclusive gate, stopping holders after the grace period.
project/freeze() {
    local WAIT=$1
    exec 189<"$LOCK_FOLDER/gate" || return 1
    if ! flock -w "$WAIT" -x 189; then
        killholders || return 1
        until flock -w 1 -x 189; do killholders || return 1; done
    fi
    killholders || return 1
}

## @fn project/advance branch tip
##   Rescue tracked changes and fast-forward the default branch.
project/advance() {
    local DEFAULT=$1 TIP=$2 OLD SUB
    rescue "$PROJ_FOLDER"
    submodules "$PROJ_FOLDER" HEAD | while IFS=$'\t' read -r SUB _; do
        if [ -e "$SUB/.git" ]; then rescue "$SUB"; fi
    done
    OLD=$(git --git-dir="$REAL_GIT" rev-parse -q --verify "$DEFAULT")
    if [ "$OLD" != "$TIP" ] &&
       ! { git --git-dir="$REAL_GIT" merge-base --is-ancestor "$OLD" "$TIP" &&
           git --git-dir="$REAL_GIT" update-ref "$DEFAULT" "$TIP" "$OLD"; }; then
        echo "forkshell.sh: no checkpoint, ${DEFAULT#refs/heads/} moved" >&2
        rm -f "$REQUEST" "$MARKER"
        return 1
    fi
}

## @fn project/apply folder tip
##   Replay the selected overlay, including whiteouts and opaque directories.
project/apply() {
    local FORK_FOLDER=$1 TIP=$2 UPPER SUBS ITEM SUB COPY
    UPPER=$FORK_FOLDER/fork
    if [ -d "$UPPER" ]; then
        find "$UPPER" -name .git -type d -prune -exec rm -rf {} +
        if [[ ${FORK_FOLDER##*/} == session-* ]]; then
            mapfile -t SUBS < <(submodules "$PROJ_FOLDER" "$TIP" | cut -f1)
            find "$UPPER" \( -name .codex -o -name .agents \) -prune -printf '%P\0' | while IFS= read -r -d '' ITEM; do
                for SUB in "${SUBS[@]}"; do if [[ $PROJ_FOLDER/$ITEM == "$SUB"/* ]]; then continue 2; fi; done
                echo "forkshell.sh: dropped $ITEM, .codex and .agents are read-only to agents" >&2
                rm -rf "${UPPER:?}/$ITEM"
            done
        fi
        find "$UPPER" -type c -printf '%P\0' | env -C "$PROJ_FOLDER" xargs -0 -r rm -rf --
        find "$UPPER" -type c -delete
        python3 -c '
import os, sys
for root, folders, files in os.walk(sys.argv[1]):
    for name in folders + files:
        path = os.path.join(root, name)
        marks = [m for m in os.listxattr(path, follow_symlinks=False) if m.startswith("user.overlay.")]
        if name not in folders:
            for mark in marks:
                os.removexattr(path, mark, follow_symlinks=False)
        elif "user.overlay.opaque" in marks:
            sys.stdout.write(os.path.relpath(path, sys.argv[1]) + "\0")' "$UPPER" | env -C "$PROJ_FOLDER" xargs -0 -r rm -rf --
        find "$UPPER" ! -type d -printf '%P\0' | while IFS= read -r -d '' ITEM; do
            if [ -d "$PROJ_FOLDER/$ITEM" ] && [ ! -L "$PROJ_FOLDER/$ITEM" ]; then rm -rf "${PROJ_FOLDER:?}/$ITEM"; fi
        done
        COPY=-alf
        if [ "$(stat -c %d "$UPPER")" != "$(stat -c %d "$PROJ_FOLDER")" ]; then COPY=-af; fi
        if ! cp "$COPY" --no-preserve=xattr "$UPPER/." "$PROJ_FOLDER/"; then
            echo "forkshell.sh: moving the view into $PROJ_FOLDER failed, the next command finishes it" >&2
            return 1
        fi
        find "$TRASH_FOLDER" -type d -exec chmod u+rwx {} + 2>/dev/null
        rm -rf "$TRASH_FOLDER"
        mv -T "$UPPER" "$TRASH_FOLDER"
    fi
}

## @fn project/refresh branch tip
##   Align the project and submodule indexes with the promoted tree.
project/refresh() {
    local DEFAULT=$1 TIP=$2 SUB SHA
    git --git-dir="$REAL_GIT" symbolic-ref HEAD "$DEFAULT"
    git -C "$PROJ_FOLDER" read-tree "$TIP"
    git -C "$PROJ_FOLDER" update-index -q --refresh > /dev/null
    submodules "$PROJ_FOLDER" "$TIP" | while IFS=$'\t' read -r SUB SHA; do
        if [ ! -e "$SUB/.git" ] || ! git -C "$SUB" cat-file -e "$SHA^{commit}" 2>/dev/null; then
            echo "forkshell.sh: ${SUB#"$PROJ_FOLDER"/} has no commit $SHA and stays as it was" >&2
            continue
        fi
        git -C "$SUB" update-ref --no-deref HEAD "$SHA"
        git -C "$SUB" read-tree "$SHA"
        git -C "$SUB" update-index -q --refresh > /dev/null
        if [ -n "$(git -C "$SUB" status --porcelain --untracked-files=no --ignore-submodules)" ]; then
            rescue "$SUB"
            git -C "$SUB" reset -q --hard "$SHA"
        fi
    done
    if [ -n "$(git -C "$PROJ_FOLDER" status --porcelain --untracked-files=no)" ]; then
        rescue "$PROJ_FOLDER"
        git -C "$PROJ_FOLDER" reset -q --hard "$TIP"
    fi
}

## @fn project/retire folder
##   Publish other views and discard the previous generation.
project/retire() {
    local FORK_FOLDER=$1 FILE BRANCH CODEX AGENT_FOLDER base generation
    base=$(cat "$LOCK_FOLDER/base") || return 1
    generation=$(cat "$LOCK_FOLDER/generation") || return 1
    for FILE in "$LOCK_FOLDER"/view/*; do
        if [ ! -f "$FILE" ]; then continue; fi
        read -r _ _ BRANCH CODEX _ < "$FILE"
        AGENT_FOLDER=$(forkfolder "$BRANCH")
        if [[ $AGENT_FOLDER != "$FORK_FOLDER" && -f $AGENT_FOLDER/git/HEAD ]]; then
            view/main publish "$AGENT_FOLDER" "$FILE" "$REAL_GIT" "$base" "$generation" ||
                echo "forkshell.sh: cannot publish $BRANCH" >&2
        fi
        view/main discard "$AGENT_FOLDER" "$FILE" || return 1
        if ! kill -0 "$CODEX" 2>/dev/null; then rm -f "$FILE"; fi
    done
}

## @fn project/prune tip
##   Collect merged session branches and unreachable Git objects.
project/prune() {
    local TIP=$1 M REF
    git --git-dir="$REAL_GIT" for-each-ref --format='%(refname)' refs/heads/ | while read -r REF; do
        case $REF in
            refs/heads/session-*)
                if git --git-dir="$REAL_GIT" merge-base --is-ancestor "$REF" "$TIP"; then
                    git --git-dir="$REAL_GIT" update-ref -d "$REF"
                fi ;;
        esac
    done
    modules "$REAL_GIT/modules" modules/ | while IFS= read -r M; do
        git --git-dir="$REAL_GIT/$M" --work-tree=/ config gc.pruneExpire never
        git --git-dir="$REAL_GIT/$M" --work-tree=/ config gc.packRefs false
        git --git-dir="$REAL_GIT/$M" --work-tree=/ for-each-ref --format='%(refname)' refs/heads/ | while read -r REF; do
            case $REF in
                refs/heads/session-*)
                    if git --git-dir="$REAL_GIT/$M" --work-tree=/ merge-base --is-ancestor "$REF" HEAD 2>/dev/null; then
                        git --git-dir="$REAL_GIT/$M" --work-tree=/ update-ref -d "$REF"
                    fi ;;
            esac
        done
        git --git-dir="$REAL_GIT/$M" --work-tree=/ gc -q --prune=now
    done
    find "$TRASH_FOLDER" -type d -exec chmod u+rwx {} + 2>/dev/null
    rm -rf "$TRASH_FOLDER"
    git -C "$PROJ_FOLDER" gc -q --prune=now || echo "project.sh: Git maintenance failed" >&2
}

## @fn project/transition wait [registration]
##   Serialize initialization, promotion and recovery. Release locks on subshell exit.
project/transition() (
    LOCK_FILE=${2:-}
    WAIT=$1
    if [[ ! $WAIT =~ ^[0-9]+$ ]]; then WAIT=60; fi

    exec 190>>"$LOCK_FOLDER/checkpoint" || exit 1
    if ! flock -n 190; then
        if [ -n "$LOCK_FILE" ] || [ -s "$LOCK_FOLDER/base" ]; then
            if [ -n "$LOCK_FILE" ]; then
                read -r _ _ BRANCH _ < "$LOCK_FILE"
                rm -f "$(forkfolder "$BRANCH")/git/checkpoint"
            fi
            echo "forkshell.sh: another checkpoint is running, run this again shortly" >&2
            exit 1
        fi
        flock 190
    fi

    if [[ ! -s $LOCK_FOLDER/base ]]; then
        project/initialize
        exit
    fi
    if [[ ! -e $MARKER ]]; then
        [[ -n $LOCK_FILE ]] || exit 0
        project/request "$LOCK_FILE" || exit 1
    fi
    if [ ! -s "$REQUEST" ]; then
        rm -f "$MARKER"
        exit 0
    fi
    { read -r TIP; read -r DEFAULT; read -r NEXT; read -r FORK_FOLDER; } < "$REQUEST" || exit 1

    project/freeze "$WAIT" || exit 1
    project/advance "$DEFAULT" "$TIP" || exit 1
    project/apply "$FORK_FOLDER" "$TIP" || exit 1
    project/refresh "$DEFAULT" "$TIP" || exit 1
    project/retire "$FORK_FOLDER" || exit 1
    project/prune "$TIP" || exit 1

    printf '%s\n' "$TIP" > "$LOCK_FOLDER/base.new" && mv -f "$LOCK_FOLDER/base.new" "$LOCK_FOLDER/base" || exit 1
    printf '%s\n' "$NEXT" > "$LOCK_FOLDER/generation" || exit 1
    rm -f "$REQUEST" "$MARKER"
    echo "forkshell.sh: ${DEFAULT#refs/heads/} is now $(git --git-dir="$REAL_GIT" rev-parse --short "$TIP"), every agent's base" >&2
)

## @fn project/drop name wait
##   Remove a named view and its branches under the checkpoint, gate and registration locks.
project/drop() (
    project/checkname "$1" || exit 1
    BRANCH=$1
    LOCK_FILE=$LOCK_FOLDER/view/$1
    FORK_FOLDER=$STATE_FOLDER/view/$1
    # [d1] finish an interrupted checkpoint; take the checkpoint lock and the gate or refuse, then the
    #      registration's lock
    project/recover "$2" || exit 1
    exec 190>>"$LOCK_FOLDER/checkpoint" 189<"$LOCK_FOLDER/gate" || exit 1
    if ! flock -n 190 || [ -e "$LOCK_FOLDER/checkpointing" ] || ! flock -n -s 189; then
        echo "forkshell.sh: a checkpoint or another delete is running, run this again shortly" >&2
        exit 1
    fi
    exec 195>>"$LOCK_FILE" || exit 1
    flock 195

    # [d2] refuse when a real HEAD, of the project or a submodule, is on BRANCH; refuse when BRANCH and the view
    #      are both missing, removing the empty registration [d1] made
    mapfile -t REPOS < <(modules "$REAL_GIT/modules" modules/)
    REPOS=(. "${REPOS[@]}")
    FOUND=''
    for M in "${REPOS[@]}"; do
        WHERE="the project"
        if [ "$M" != . ]; then WHERE=.git/$M; fi
        if [ "$(gitdir "$REAL_GIT/$M" symbolic-ref -q HEAD)" = "refs/heads/$BRANCH" ]; then
            echo "forkshell.sh: the HEAD of $WHERE is on $BRANCH, check out another branch there first" >&2
            exit 1
        fi
        if gitdir "$REAL_GIT/$M" rev-parse -q --verify "refs/heads/$BRANCH" > /dev/null; then FOUND=1; fi
    done
    if [ -z "$FOUND" ] && [ ! -e "$FORK_FOLDER" ] && [ ! -s "$LOCK_FILE" ]; then
        rm -f "$LOCK_FILE"
        echo "forkshell.sh: there is no branch or view $BRANCH" >&2
        exit 1
    fi

    # [d3] kill a live holder, ending every command in the view, and delete the view folder
    view/discard || exit 1

    # [d4] delete BRANCH in each real submodule, deepest first, then in the real project, each printing its old tip;
    #      the registration last
    RC=0
    for ((I = ${#REPOS[@]} - 1; I >= 0; I--)); do
        M=${REPOS[I]}
        WHERE="the project"
        if [ "$M" != . ]; then WHERE=.git/$M; fi
        OLD=$(gitdir "$REAL_GIT/$M" rev-parse -q --verify "refs/heads/$BRANCH") || continue
        if gitdir "$REAL_GIT/$M" update-ref -d "refs/heads/$BRANCH" "$OLD"; then
            echo "forkshell.sh: deleted branch $BRANCH of $WHERE, it was $OLD" >&2
        else
            echo "forkshell.sh: cannot delete branch $BRANCH of $WHERE" >&2
            RC=1
        fi
    done
    rm -f "$LOCK_FILE"
    echo "forkshell.sh: deleted the view of $BRANCH" >&2
    exit "$RC"
)

## @fn project/checkname name
##   Protect the default branch on every route to a view.
project/checkname() {
    if [[ refs/heads/$1 == "$(defaultbranch "$REAL_GIT")" ]]; then
        echo "forkshell.sh: $1 is the default branch, which only a checkpoint moves" >&2
        return 1
    fi
}

## @fn create
##   Construct the project or validate its existing base.
project/create() {
    mkdir -p "$STATE_FOLDER/view" "$LOCK_FOLDER/view" || return 1
    [[ ! -e $REAL_GIT/alt && ! -L $REAL_GIT/alt ]] && ln -s . "$REAL_GIT/alt"
    [[ $(readlink "$REAL_GIT/alt") == . ]] || return 1
    : >> "$LOCK_FOLDER/gate" || return 1
    : >> "$LOCK_FOLDER/checkpoint" || return 1
    if [[ ! -s $LOCK_FOLDER/base ]]; then project/transition 0 || return 1; fi
    [[ -e $LOCK_FOLDER/generation ]] || echo 0 > "$LOCK_FOLDER/generation" || return 1
    gitdir "$REAL_GIT" cat-file -e "$(cat "$LOCK_FOLDER/base")^{commit}" &&
        [[ $(cat "$LOCK_FOLDER/generation") =~ ^[0-9]+$ ]]
}

## @fn open name owner
##   Create or reopen the current generation's view.
##   @process[in] owner controlling process
project/open() {
    local name=$1 owner=$2 base generation registration folder
    [[ $owner =~ ^[1-9][0-9]*$ && -d /proc/$owner ]] || return 2
    project/checkname "$name" || return 1
    base=$(cat "$LOCK_FOLDER/base") || return 1
    generation=$(cat "$LOCK_FOLDER/generation") || return 1
    registration=$LOCK_FOLDER/view/$name
    folder=$STATE_FOLDER/view/$name
    if ! gitdir "$REAL_GIT" show-ref --verify --quiet "refs/heads/$name"; then
        gitdir "$REAL_GIT" update-ref "refs/heads/$name" "$base" "" 2>/dev/null ||
            gitdir "$REAL_GIT" show-ref --verify --quiet "refs/heads/$name" || return 1
    fi
    view/main create "$folder" "$registration" "$REAL_GIT" "$name" "$base" "$generation" "$owner"
}

## @fn checkpoint name wait
##   Promote the requested published tip. Wait up to wait seconds for running commands.
project/checkpoint() {
    [[ -s $LOCK_FOLDER/view/$1 && -s $STATE_FOLDER/view/$1/git/checkpoint ]] || return 1
    project/transition "$2" "$LOCK_FOLDER/view/$1"
}

## @fn recover wait
##   Finish a pending checkpoint using the supplied preemption timeout.
project/recover() {
    [[ ! -e $LOCK_FOLDER/checkpointing ]] || project/transition "$1"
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


## @fn project/gate
##   Hold the shared gate until publication. Refuse entry during a checkpoint.
project/gate() {
    exec 189<"$LOCK_FOLDER/gate" || return 1
    if ! flock -ns 189 || [[ -e $LOCK_FOLDER/checkpointing ]]; then
        echo "forkshell.sh: a checkpoint is running, run this again shortly" >&2
        return 1
    fi
}

## @fn project/run name owner whitelist cwd wait command...
##   Keep the view in one generation through execution and publication.
project/run() {
    local name=$1 owner=$2 policy=$3 cwd=$4 wait=$5 rc=0
    local folder=$STATE_FOLDER/view/$1 registration=$LOCK_FOLDER/view/$1
    local base generation
    shift 5
    project/recover "$wait" || return 1
    project/gate || return 1
    project/open "$name" "$owner" || return 1
    base=$(cat "$LOCK_FOLDER/base") || return 1
    generation=$(cat "$LOCK_FOLDER/generation") || return 1
    view/main execute "$folder" "$registration" "$PROJ_FOLDER" "$policy" "$cwd" "$@" || rc=$?
    view/main publish "$folder" "$registration" "$REAL_GIT" "$base" "$generation" || {
        if [[ $rc == 0 ]]; then rc=1; fi
    }
    exec 189<&-
    if [[ -e $folder/git/checkpoint ]]; then
        project/checkpoint "$name" "$wait" || { if [[ $rc == 0 ]]; then rc=1; fi; }
    fi
    return "$rc"
}

## @fn project/bind folder
##   Bind shared paths for the current invocation.
project/bind() {
    [[ -d $1/.git ]] || return 2
    PROJ_FOLDER=$(realpath -e -- "$1") || return 2
    REAL_GIT=$PROJ_FOLDER/.git
    STATE_FOLDER=$REAL_GIT/saddler
    LOCK_FOLDER=$STATE_FOLDER/lock
    MARKER=$LOCK_FOLDER/checkpointing
    REQUEST=$LOCK_FOLDER/request
    TRASH_FOLDER=$STATE_FOLDER/trash
    local path
    for path in "$REAL_GIT" "$STATE_FOLDER" "$STATE_FOLDER/view" "$LOCK_FOLDER" "$LOCK_FOLDER"/{view,base,generation,gate,checkpoint}; do
        [[ ! -L $path ]] || return 1
    done
}

if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return; fi
project/bind "$2" || exit $?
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
if [[ $1 == open ]]; then project/gate || exit 1; fi
"project/$1" "${@:3}"
