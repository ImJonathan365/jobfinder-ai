#!/bin/sh
# Run from the repository root. Keep the Ollama cgroup separate from the client.
set -euC
compose_pilot() {
    docker compose -f compose.ollama.yaml "$@"
}
out=${1:-./artifacts/ollama}
mkdir -p "$out"
if [ -e "$out/results.jsonl" ] || [ -e "$out/resources.txt" ]; then
    echo "Choose a fresh output directory to preserve existing measurements." >&2
    exit 1
fi
compose_pilot up -d --wait ollama
stop=/tmp/benchmark-stop-$$
compose_pilot exec -T ollama sh -ec '
    cd /sys/fs/cgroup
    while [ ! -e "$1" ]; do
        printf "%s " "$(date +%s%3N)"
        awk "/^usage_usec / {printf \"%s \", \$2}" cpu.stat
        printf "%s " "$(cat memory.current)"
        awk "/^anon / {print \$2}" memory.stat
        sleep 0.5
    done
' measure "$stop" > "$out/resources.txt" &
monitor=$!
finish() {
    compose_pilot exec -T ollama touch "$stop"
    wait "$monitor"
}
trap finish EXIT
if [ "$#" -gt 0 ]; then shift; fi
compose_pilot run --rm --no-deps -T benchmark python -m tests.ollama_benchmark "$@" > "$out/results.jsonl"
compose_pilot exec -T ollama sh -ec 'ollama ps; cat /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events'
tail -1 "$out/results.jsonl"
