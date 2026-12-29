#!/bin/sh
# Only the owner can start the device flow, in a private terminal.
set -eu
. ./scripts/codex-policy.sh

private=type=volume,source=jobfinder-codex-auth-v1,destination=/run/secrets,noexec,nosuid,nodev
fixture=type=volume,source=jobfinder-codex-check-v1,destination=/run/secrets,noexec,nosuid,nodev
channel=type=volume,source=jobfinder-codex-channel-v1,destination=/run/egress,noexec,nosuid,nodev

case "${1:-}" in
    status) codex_runner --mount "$private" "$image" python account.py status ;;
    verify|usage|pilot|live) ;;
    login)
        if ! [ -t 0 ] || ! [ -t 1 ] || ! [ -t 2 ]; then
            echo "Sign in from a private terminal." >&2
            exit 1
        fi ;;
    *) echo "Choose verify, login, usage or status." >&2; exit 2 ;;
esac

# This short-lived helper receives only the local socket volume. No credentials.
relay=$(codex_container -d --name jobfinder-codex-egress --network=pasta --timeout=900 \
    --cpus=0.25 --pids-limit=24 --memory=64m --memory-swap=64m \
    --mount "$channel" "$image" python egress.py)
trap 'podman --remote=false stop -t 2 "$relay" >/dev/null' EXIT
trap 'exit 1' HUP INT TERM

(codex_runner --mount "$fixture" "$image" python test_account.py) >&2
(codex_runner --mount "$fixture" --mount "$channel,ro" "$image" python account.py verify) >&2
if [ "$1" = login ]; then
    (codex_runner -it --mount "$private" --mount "$channel,ro" "$image" python account.py login)
elif [ "$1" = usage ]; then
    (codex_runner --mount "$private" --mount "$channel,ro" "$image" python account.py usage)
elif [ "$1" = pilot ] || [ "$1" = live ]; then
    (codex_runner -i --mount "$private" --mount "$channel,ro" "$image" python account.py "$1")
fi
