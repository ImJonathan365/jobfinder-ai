#!/bin/sh
# Run from the repository root after importing the Compose probe image.
set -eu

if [ "$(id -u)" -eq 0 ] || [ "$(podman --remote=false info -f '{{.Host.Security.Rootless}}')" != true ]; then
    echo "This probe requires local rootless Podman." >&2
    exit 1
fi

image=$(podman --remote=false image inspect --format '{{.Id}}' docker.io/library/jobfinder-probe-probe:latest)
probe() {
    podman --remote=false run --pull=never --rm -i --user 1000:1000 --init \
        --network=none --read-only --read-only-tmpfs=false --cap-drop=ALL \
        --security-opt=no-new-privileges --passwd=false --no-hosts --http-proxy=false \
        --log-driver=none --cpus=1 --pids-limit=96 --memory=512m --memory-swap=512m \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        --tmpfs /codex-home:rw,nosuid,nodev,noexec,U,mode=0700,size=32m \
        "$image" "$@"
}

probe python - < runner/test_namespaces.py
probe python isolation.py < /dev/null
probe python -m unittest -v test_process < /dev/null
probe python - < runner/test_inference.py
