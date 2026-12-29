#!/bin/sh
# Run from the repository root. Keep the Ollama cgroup separate from the client.
set -euC
compose_pilot() {
    docker compose -f compose.ollama.yaml "$@"
}
out=${1:-./artifacts/ollama}
mkdir -p "$out"
if [ -e "$out/results.jsonl" ] || [ -e "$out/resources.txt" ] || [ -e "$out/host-memory.txt" ]; then
    echo "Choose a fresh output directory to preserve existing measurements." >&2
    exit 1
fi
check_memory() {
    # Linux reports MemAvailable in KiB and full memory pressure as a percentage.
    available=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    pressure=$(awk '/^full / {split($2, a, "="); print a[2]}' /proc/pressure/memory)
    printf '%s %s %s\n' "$(date +%s)" "$available" "$pressure" >> "$out/host-memory.txt"
    awk -v kb="$available" -v psi="$pressure" 'BEGIN {exit !(kb >= 1048576 && psi != "" && psi < 5)}'
}
if ! check_memory; then
    echo "Insufficient available memory or high memory pressure." >&2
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
watch_host() {
    while kill -0 "$monitor" 2>/dev/null; do
        if ! check_memory; then
            echo "Stopping the pilot to protect host memory." >&2
            compose_pilot stop -t 3 ollama
            exit 1
        fi
        sleep 1
    done
}
watch_host &
watchdog=$!
finish() {
    if kill -0 "$monitor" 2>/dev/null; then
        compose_pilot exec -T ollama touch "$stop" || :
    fi
    wait "$monitor" || :
    wait "$watchdog"
}
trap finish EXIT
if [ "$#" -gt 0 ]; then shift; fi
compose_pilot run --rm --no-deps -T benchmark python -m tests.ollama_benchmark "$@" > "$out/results.jsonl"
compose_pilot exec -T ollama sh -ec 'ollama ps; cat /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events'
tail -1 "$out/results.jsonl"
