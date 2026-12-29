#!/usr/bin/env bash
# Two anonymous pipes. Only stderr carries test output.
set -euo pipefail
runner=(sh scripts/codex-container.sh python offline.py)
stack=(docker compose -p jobfinder-codex-test -f compose.yaml -f compose.test.yaml)
case "${1:-}" in
    --live) module=app.ai.bridge; runner=(sh scripts/codex-account.sh live); stack=(docker compose) ;;
    --pilot) module=tests.codex_pilot; runner=(sh scripts/codex-account.sh pilot) ;;
    --cv-pilot) module=tests.resume_pilot; runner=(sh scripts/codex-account.sh pilot) ;;
    --test) module=tests.codex_integration ;;
    --offline) module=app.ai.bridge ;;
    *) echo "Choose --test, --offline, --pilot, --cv-pilot or --live." >&2; exit 2 ;;
esac
coproc RUNNER { exec "${runner[@]}"; }
runner_pid=$RUNNER_PID
writer=${RUNNER[1]}
trap 'kill "$runner_pid" 2>/dev/null || true' EXIT
"${stack[@]}" exec -T app python -m "$module" <&"${RUNNER[0]}" >&"$writer"
exec {writer}>&-
wait "$runner_pid"
trap - EXIT
