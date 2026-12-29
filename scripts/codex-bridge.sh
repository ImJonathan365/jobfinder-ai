#!/usr/bin/env bash
# Two anonymous pipes. Only stderr carries test output.
set -euo pipefail
case "${1:-}" in
    --test) module=tests.codex_integration ;;
    --offline) module=app.ai.bridge ;;
    *) echo "Choose --test or --offline." >&2; exit 2 ;;
esac
coproc RUNNER { exec sh scripts/codex-container.sh python offline.py; }
runner_pid=$RUNNER_PID
writer=${RUNNER[1]}
trap 'kill "$runner_pid" 2>/dev/null || true' EXIT
docker compose -p jobfinder-codex-test -f compose.yaml -f compose.test.yaml \
    exec -T app python -m "$module" <&"${RUNNER[0]}" >&"$writer"
exec {writer}>&-
wait "$runner_pid"
trap - EXIT
