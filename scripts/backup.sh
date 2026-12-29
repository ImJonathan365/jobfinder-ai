#!/bin/sh
# Freeze application writes for a matched PostgreSQL archive and CV directory.
set -eu
umask 077
cd "$(dirname "$0")/.."
running=$(docker compose ps --status running --services)
for service in db app; do
    if ! printf '%s\n' "$running" | grep -qx "$service"; then
        echo "Start both services before creating a backup." >&2
        exit 1
    fi
done
mkdir -p backups
target=$(mktemp -d "backups/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
echo "Writing private backup to $target"
trap 'docker compose start --wait app >&2 || exit 1' EXIT
trap 'exit 1' HUP INT TERM
docker compose stop app
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$target/jobfinder.dump"
docker compose run --rm -T --no-deps --entrypoint tar app -C /data/artifacts -czf - . > "$target/artifacts.tar.gz"
docker compose exec -T db pg_restore -l < "$target/jobfinder.dump" > /dev/null
docker compose exec -T db tar -tzf - < "$target/artifacts.tar.gz" > /dev/null
(
    cd "$target"
    sha256sum jobfinder.dump artifacts.tar.gz > checksums.tmp
    mv checksums.tmp SHA256SUMS
)
echo "Backup archives checked. Keep all three files together."
