#!/usr/bin/env bash
## @object Holder registration display
##   @file[in,out] registration
##     PID and birth time. Preserve generation, branch and owner.
##   @file[in,out] display
##     X display number and absolute whitelist path, one per line
##   @process[in,out] recorded namespace holder and its descendants
##   @exit 1 refused, 2 invalid arguments, 3 absent, or command status

## @fn starttime pid
##   @stdout process birth time in clock ticks
starttime() {
    local STAT=''
    { read -r STAT < "/proc/$1/stat"; } 2>/dev/null
    cut -d' ' -f20 <<< "${STAT##*) }"
}
## @fn modules directory prefix
##   @stdout submodule Git directories in parent-first order
modules() {
    local ENTRY
    for ENTRY in "$1"/*/; do
        ENTRY=${ENTRY%/}
        if [ -f "$ENTRY/HEAD" ] && [ -d "$ENTRY/objects" ]; then
            echo "$2${ENTRY##*/}"
            modules "$ENTRY/modules" "$2${ENTRY##*/}/modules/"
        elif [ -d "$ENTRY" ]; then
            modules "$ENTRY" "$2${ENTRY##*/}/"
        fi
    done
}
## @fn holder/checkout base modules...
##   Initialize indexes once, after the overlay and submodule Git mounts exist.
holder/checkout() {
    local base=$1 m rel target path
    local checkout='
        git read-tree "$1" || exit 1
        if [[ $(git config core.sparseCheckout) == true ]]; then
            git ls-files -z -- ":(glob)**/.codex/**" ":(glob)**/.agents/**" |
                git update-index -z --skip-worktree --stdin || exit 1
        fi
        git update-index -q --refresh > /dev/null
        git read-tree -m -u "$1" HEAD'
    local -a enter=(nsenter -t "$HOLDER" -U -m -p --preserve-credentials -- env -C)
    "${enter[@]}" "$PROJ_FOLDER" bash -c "$checkout" _ "$base" || return 1
    for m in "${@:2}"; do
        rel=$(git --git-dir="$REAL_GIT/$m" config core.worktree) || continue
        path=$(realpath -m "$REAL_GIT/$m/$rel") || return 1
        [[ $path == "$PROJ_FOLDER/"* && -e $path/.git ]] || continue
        target=$(git --git-dir="$REAL_GIT/$m" rev-parse --verify HEAD) || return 1
        "${enter[@]}" "$path" bash -c "$checkout" _ "$target" || return 1
    done
}

## @fn holder/start base
##   Start a holder and initialize the mounted worktrees.
holder/start() {
    local START HOLD M i
    local -a LAUNCH MOUNTS mounted=()
    LAUNCH=(bwrap --dev-bind / /)
    if [ -d /etc/ssh/ssh_config.d ]; then LAUNCH+=(--tmpfs /etc/ssh/ssh_config.d --remount-ro /etc/ssh/ssh_config.d); fi
    HOLD='echo ready >&8; read -r _ <&7 && exec sleep infinity 7<&-; kill -KILL -1'
    if [[ $BRANCH == session-* ]] && command -v Xvfb > /dev/null; then
        HOLD='exec {P}< <(exec Xvfb -displayfd 1 -nolisten tcp -nolisten unix -screen 0 1920x1080x24 2> /dev/null 6>&- 7<&- 8>&-); '\
'read -r -t 3 N <&$P && echo "$N" >&6; exec 6>&- {P}<&-; '$HOLD
    fi
    MOUNTS=()
    while IFS= read -r M; do
        if [ -d "$REAL_GIT/$M/refs/heads" ] && [ -d "$PRIVATE/$M/refs/remotes/saddler" ]; then
            mounted+=("$M")
            MOUNTS+=(--ro-bind "$REAL_GIT/$M/refs/heads" "$PROJ_FOLDER/.git/$M/refs/remotes/saddler")
        fi
    done < <(modules "$PRIVATE/modules" modules/)
    while IFS= read -r -d '' M; do
        MOUNTS+=(--ro-bind "$M" "$M")
    done < <(find "$PROJ_FOLDER" -path "$PROJ_FOLDER/.git" -prune -o -name .git -type d -print0 -prune)
    START=$(mktemp -d) || exit 1
    mkfifo "$START/go" || exit 1
    exec 192<>"$START/go"
    setsid "${LAUNCH[@]}" --unshare-pid --proc /proc \
        --overlay-src "$PROJ_FOLDER" --overlay "$FORK_FOLDER/fork" "$FORK_FOLDER/work" "$PROJ_FOLDER" \
        --bind "$PRIVATE" "$PROJ_FOLDER/.git" \
        --ro-bind "$REAL_GIT/refs/heads" "$PROJ_FOLDER/.git/refs/remotes/saddler" \
        "${MOUNTS[@]}" \
        --ro-bind "$REAL_GIT" "$REAL_GIT/alt" --tmpfs "$REAL_GIT/alt/saddler" \
        --ro-bind "$HERE" "$HERE" \
        --info-fd 9 --chdir / -- bash -c "$HOLD" \
        6>"$FORK_FOLDER/display" 7<"$START/go" 8>"$START/ready" 9>"$START/info" 189<&- 192>&- 195>&- </dev/null >/dev/null 2>"$START/err" &
    for i in $(seq 1 300); do
        if [ -s "$START/ready" ]; then break; fi
        sleep 0.02
    done
    HOLDER=$(sed -n 's/.*"child-pid": *\([0-9]*\).*/\1/p' "$START/info")
    if [ -z "$HOLDER" ] || [ ! -s "$START/ready" ]; then
        echo "forkshell.sh: no holder: $(head -c 300 "$START/err")" >&2
        rm -rf "$START"
        exit 1
    fi
    rm -rf "$START"
    BORN=$(starttime "$HOLDER")
    echo go >&192
    exec 192>&-
    if [[ ! -f $PRIVATE/index ]] && ! holder/checkout "$1" "${mounted[@]}"; then
        kill -KILL "$HOLDER" 2>/dev/null
        echo "forkshell.sh: cannot check $BRANCH out over the real project" >&2
        return 1
    fi
    printf '%s %s %s %s %s\n' "$HOLDER" "$GENERATION" "$BRANCH" "$CODEX_PID" "$BORN" > "$LOCK_FILE"
    setsid bash -c 'while kill -0 "$0" 2>/dev/null && kill -0 "$1" 2>/dev/null; do sleep 1; done; kill -KILL "$1" 2>/dev/null' \
        "$CODEX_PID" "$HOLDER" 189<&- 195>&- </dev/null >/dev/null 2>&1 &
}

## @fn create project view owner whitelist
##   Construct a holder or validate an existing holder for this view.
##   @folder[in] project overlay lower directory
##   @folder[in,out] view private Git and overlay storage
##   @process[in] owner controlling process
##   @file[in] whitelist filesystem policy
holder/create() {
    local base
    [[ $1 == "$PROJ_FOLDER" && $2 == "$FORK_FOLDER" && $3 == "$CODEX_PID" ]] || return 2
    [[ $BRANCH != session-* || ( $4 == /* && $4 != *$'\n'* && -f $4 && -r $4 ) ]] || return 2
    [[ -d /proc/$3 && -f $PRIVATE/HEAD && -d $2/fork && -d $2/work ]] || return 1
    [[ $GENERATION == "$(cat "$LOCK_FOLDER/generation")" ]] || return 1
    if [[ $LIVE ]]; then
        if [[ -z $POLICY ]]; then
            [[ -s $DISPLAY_FILE ]] || printf '\n' > "$DISPLAY_FILE" || return 1
            printf '%s\n' "$4" >> "$DISPLAY_FILE" || return 1
            POLICY=$4
        fi
        [[ $POLICY == "$4" ]]
        return
    fi
    base=$(cat "$LOCK_FOLDER/base") || return 1
    holder/start "$base" || return 1
    [[ -s $DISPLAY_FILE ]] || printf '\n' > "$DISPLAY_FILE" || return 1
    printf '%s\n' "$4" >> "$DISPLAY_FILE"
}

## @fn holder/execute cwd command...
##   Forward the command and return its exit status or 3 for an absent holder.
holder/execute() {
    local rc=0 NUMBER LINES CWD i
    local -a WRAP=() SCREEN=()
    [[ $LIVE ]] || return 3
    [[ $1 == /* ]] || return 2
    flock -u 195 || return 1
    exec 195<&-
    CWD=$1
    if [ ! -d "/proc/$HOLDER/root$CWD" ]; then CWD=$PROJ_FOLDER; fi
    if [[ $BRANCH == session-* ]]; then
        [[ $POLICY == /* && -f $POLICY ]] || return 1
        SCREEN=(-u WAYLAND_DISPLAY -u XDG_SESSION_TYPE -u DISPLAY)
        NUMBER=''
        { read -r NUMBER < "$FORK_FOLDER/display"; } 2>/dev/null
        if [[ $NUMBER =~ ^[0-9]+$ ]]; then SCREEN=(-u WAYLAND_DISPLAY -u XDG_SESSION_TYPE "DISPLAY=:$NUMBER"); fi
        exec {LINES}< <(printf 'rw %s\nguard %s\n' "$PROJ_FOLDER" "$PROJ_FOLDER")
        WRAP=("$HERE/whitelist.sh" "$POLICY" "/dev/fd/$LINES" \
              -- --unshare-pid --die-with-parent --chdir "$CWD" --)
    fi
    nsenter -t "$HOLDER" -U -m -p --preserve-credentials -- env -C "$CWD" "${SCREEN[@]}" "${WRAP[@]}" "${@:2}" 189<&- 195>&- || rc=$?
    if [ "$rc" -ge 128 ]; then
        for i in $(seq 1 100); do if ! kill -0 "$HOLDER" 2>/dev/null; then break; fi; sleep 0.01; done
    fi
    if [ "$rc" -ne 0 ] && ! kill -0 "$HOLDER" 2>/dev/null; then
        echo "forkshell.sh: a checkpoint or a delete preempted this command, run it again" >&2
        exit "$rc"
    fi
    return "$rc"
}

## @fn holder/status
##   @stdout Git status of the live mounted worktree for checkpoint validation
holder/status() {
    [[ $LIVE ]] || return 3
    nsenter -t "$HOLDER" -U -m -p --preserve-credentials -- env -C "$PROJ_FOLDER" git status --porcelain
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

## @fn holder/main method registration display args...
##   Bind a holder for the duration of a single call.
holder/main() {
    local LOCK_FILE DISPLAY_FILE PROJ_FOLDER REAL_GIT LOCK_FOLDER FORK_FOLDER PRIVATE
    local HOLDER GENERATION BRANCH CODEX_PID BORN LIVE POLICY
    case $1:$# in
        create:7|delete:3|status:3) ;;
        execute:*) [[ $# -ge 5 ]] || return 2 ;;
        *) return 2 ;;
    esac
    LOCK_FILE=$2
    DISPLAY_FILE=$3
    [[ $2 == /*/.git/saddler/lock/view/* ]] || return 2
    PROJ_FOLDER=${2%/.git/saddler/lock/view/*}
    REAL_GIT=$PROJ_FOLDER/.git
    LOCK_FOLDER=$REAL_GIT/saddler/lock
    FORK_FOLDER=$REAL_GIT/saddler/view/${2##*/}
    PRIVATE=$FORK_FOLDER/git
    [[ ${2##*/} =~ ^[A-Za-z0-9_@-][A-Za-z0-9_@.-]*$ && ${2##*/} != HEAD ]] || return 2
    [[ $3 == "$FORK_FOLDER/display" && $2 == "$LOCK_FOLDER/view/${2##*/}" ]] || return 2
    [[ $(realpath -m -- "$2") == "$2" && $(realpath -m -- "$3") == "$3" ]] || return 1
    if [[ ! -s $LOCK_FILE ]]; then
        [[ $1 == delete ]] && return 0
        return 3
    fi
    if [[ ! /proc/$BASHPID/fd/195 -ef $LOCK_FILE ]]; then exec 195<"$LOCK_FILE" || return 1; fi
    flock 195 || return 1
    read -r HOLDER GENERATION BRANCH CODEX_PID BORN < "$LOCK_FILE" || return 1
    [[ $BRANCH == "${2##*/}" && $CODEX_PID =~ ^[1-9][0-9]*$ && $GENERATION =~ ^[0-9]+$ ]] || return 1
    LIVE=''
    if [[ $HOLDER =~ ^[1-9][0-9]*$ && $BORN =~ ^[0-9]+$ && $(starttime "$HOLDER") == "$BORN" ]]; then
        if [[ /proc/$HOLDER/root$PROJ_FOLDER/.git -ef $PRIVATE ]]; then LIVE=1; fi
    fi
    POLICY=''
    if [[ -f $DISPLAY_FILE ]]; then { read -r _; read -r POLICY; } < "$DISPLAY_FILE" || :; fi
    "holder/$1" "${@:4}"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    HERE=$(dirname "$(readlink -f "$0")")
    [[ $1 != status ]] || exit 2
    holder/main "$@"
fi
