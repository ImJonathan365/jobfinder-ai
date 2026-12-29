#!/bin/sh
set -eu
. ./scripts/codex-policy.sh
codex_runner -i "$image" "$@"
