#!/bin/sh
set -eu
umask 077
if [ "$(id -u)" = 0 ]; then
    echo "Run setup as a non-root user." >&2
    exit 1
fi
if [ ! -f .env ]; then
    sed "s/^APP_UID=.*/APP_UID=$(id -u)/" .env.example > .env
fi
mkdir -p secrets
for file in secrets/db_password secrets/test_db_password; do
    if [ ! -e "$file" ]; then
        od -An -N32 -tx1 /dev/urandom | tr -d ' \n' > "$file"
    fi
    test -s "$file" || { echo "Empty database password file." >&2; exit 1; }
done
