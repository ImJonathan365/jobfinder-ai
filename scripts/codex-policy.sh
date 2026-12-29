# Sourced by both launchers. Resolve the local image once, with no remote fallback.
if [ "$(id -u)" -eq 0 ] || [ "$(podman --remote=false info -f '{{.Host.Security.Rootless}}')" != true ]; then
    echo "Local rootless Podman required." >&2
    exit 1
fi
image=$(podman --remote=false image inspect --format '{{.Id}}' docker.io/library/jobfinder-probe-probe:latest)

codex_container() {
    exec podman --remote=false run --pull=never --rm --user 1000:1000 --init \
        --read-only --read-only-tmpfs=false --cap-drop=ALL --security-opt=no-new-privileges \
        --passwd=false --no-hosts --http-proxy=false --log-driver=none "$@"
}

codex_runner() {
    codex_container --network=none --cpus=1 --pids-limit=96 --memory=512m --memory-swap=512m \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        --tmpfs /codex-home:rw,nosuid,nodev,noexec,U,mode=0700,size=32m "$@"
}
