#!/bin/sh
# Run from the repository root after importing the Compose probe image.
set -eu

probe() {
    sh scripts/codex-container.sh "$@"
}

probe python - < runner/test_namespaces.py
probe python isolation.py < /dev/null
probe python -m unittest -v test_process < /dev/null
probe python - < runner/test_inference.py
