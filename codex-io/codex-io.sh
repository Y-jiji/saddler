#!/usr/bin/env bash
# Run local Codex with volatile logs and caches and its usual persistent session store.
set -eu

case ${1:-} in
    agents|remote-control|queue|login|logout|completion|update|doctor|help|--version|-V|--help|-h)
        exec codex "$@" ;;
esac

MODE=(--no-daemon)
for ARG in "$@"; do
    case $ARG in
        --) break ;;
        --no-daemon) MODE=() ;;
        --remote|--remote=*|--log-dir|--log-dir=*|log_dir=*|-clog_dir=*|--config=log_dir=*)
            exec codex "$@" ;;
    esac
done

# A stable directory lets simultaneous clients share the same SQLite WAL.
private() {
    [[ -d $1 && ! -L $1 && -O $1 && -w $1 && -x $1 ]] &&
        [[ $(stat -c %a -- "$1") == 700 && $(stat -f -c %T -- "$1") == tmpfs ]]
}

RUNTIME=${XDG_RUNTIME_DIR:-/run/user/$UID}
LOGS=$RUNTIME/codex-logs
if [[ $RUNTIME != /* || $RUNTIME == *"'"* || $RUNTIME == *[[:cntrl:]]* ]] ||
   ! private "$RUNTIME" || ! mkdir -p -m 700 -- "$LOGS" || ! private "$LOGS"; then
    echo 'codex-io: private tmpfs unavailable. Using normal disk logging.' >&2
    exec codex "$@"
fi

# Mount directories for atomic catalog replacements. The model cache is written in place.
DIRS=(cache/codex_apps_tools cache/codex_apps_server_info cache/remote_plugin_catalog shell_snapshots)
MOUNTS=(--dev-bind / /)

# Prepare mount points once per Codex home. Never move or truncate existing files.
prepare() (
    umask 077
    flock -x 9 || exit 1
    local DIR FILE
    [[ ! -L $STATE/cache ]] || exit 1
    for DIR in "${DIRS[@]}"; do
        [[ ! -L $STATE/$DIR && ! -L $RAM/$DIR ]] || exit 1
        mkdir -p -- "$STATE/$DIR" "$RAM/$DIR" || exit 1
    done
    for FILE in "$STATE/models_cache.json" "$RAM/models_cache.json"; do
        [[ ! -L $FILE && ( ! -e $FILE || -f $FILE ) ]] || exit 1
    done
    if [[ ! -e $STATE/models_cache.json ]]; then
        (set -C; : > "$STATE/models_cache.json") || exit 1
    fi
    if [[ ! -e $RAM/models_cache.json ]]; then
        cp -- "$STATE/models_cache.json" "$RAM/models_cache.json" || exit 1
    fi
)

cache_mounts() {
    local STATE RAM KEY ITEM
    command -v bwrap >/dev/null || return 1
    STATE=$(realpath -m -- "${CODEX_HOME:-$HOME/.codex}") || return 1
    KEY=$(printf '%s' "$STATE" | sha256sum) || return 1
    RAM="$RUNTIME/codex-cache-${KEY:0:24}"
    mkdir -p -m 700 -- "$RAM" && private "$RAM" || return 1
    [[ ! -L $RAM/cache ]] || return 1
    prepare 9< "$RAM" || return 1
    for ITEM in models_cache.json "${DIRS[@]}"; do
        MOUNTS+=(--bind "$RAM/$ITEM" "$STATE/$ITEM")
    done
    # Check namespace support before launch. Never retry a failed user command.
    bwrap "${MOUNTS[@]}" -- /bin/true
}

if ! cache_mounts; then
    echo 'codex-io: cannot mount disposable caches. Only logs will use tmpfs.' >&2
    MOUNTS=()
else
    MOUNTS=(bwrap "${MOUNTS[@]}" --)
fi

# Only app-server accepts --log-dir on Codex 0.180.0.
if [[ ${1:-} == app-server ]]; then
    shift
    exec "${MOUNTS[@]}" codex app-server --log-dir "$LOGS" "$@"
fi
exec "${MOUNTS[@]}" codex "${MODE[@]}" -c "log_dir='$LOGS'" "$@"
