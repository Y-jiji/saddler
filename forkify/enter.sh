# Sourced before Bash evaluates a Codex command. Never intercept nested shells.
unset BASH_ENV
if [[ -z ${CODEX_THREAD_ID:-} || -z ${BASH_EXECUTION_STRING:-} ]]; then
    echo "enter.sh: missing Codex thread id or command" >&2
    exit 126
fi
exec "$HOME/.codex/saddler/sandbox.sh" "$BASH_EXECUTION_STRING"
exit 126
