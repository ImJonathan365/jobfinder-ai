#!/bin/sh
# Run in the foreground. Keep model access separate from normal startup.
set -eu
cd "$(dirname "$0")"

case "${1:-}" in
    start)
        sh setup.sh
        docker compose up -d --wait
        echo "Open http://$(docker compose port app 8000)"
        ;;
    ai)
        if ! docker compose exec -T app python -c '
from urllib.request import urlopen
from app.ai.bridge import FIXTURE
if FIXTURE:
    raise SystemExit(1)
urlopen("http://127.0.0.1:8000/health/ready", timeout=5).close()'; then
            echo "Start the regular stack with sh jobfinder.sh start first." >&2
            exit 1
        fi
        echo "Checking the subscription bridge. Press Ctrl+C to disconnect."
        exec bash scripts/codex-bridge.sh --live
        ;;
    status)
        docker compose ps
        if docker compose ps --status running --services | grep -qx app; then
            docker compose exec -T app python -c '
import json
from urllib.request import urlopen
with urlopen("http://127.0.0.1:8000/api/v1/ai/status", timeout=5) as response:
    status = json.load(response)
print("Codex bridge:", status["auth"] if status["enabled"] else "disconnected")'
        fi
        ;;
    stop) exec docker compose stop ;;
    backup) exec sh scripts/backup.sh ;;
    *) echo "Usage: sh jobfinder.sh start|ai|status|stop|backup" >&2; exit 2 ;;
esac
