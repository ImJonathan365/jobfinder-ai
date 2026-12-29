# Deployment

## Compose topology

Use Docker Engine 28+ and the Compose plugin on Linux. No Python, Node, LaTeX, PostgreSQL, or Codex installation on the host is required.

Phase 5 uses Compose for `app` and `db`. The multi-stage Dockerfile builds the SPA using Node 24.24.0 and installs the backend in a Python 3.13.18 virtual environment. It runs the frontend tests and type checks during the build. It uses `npm ci` with `frontend/package-lock.json` and `uv sync --locked` with `backend/uv.lock`. PostgreSQL 17.12 uses the named `pgdata` volume and an internal network shared only with the app. APScheduler 3.11.4 runs inside the single Uvicorn worker. The optional assessment runner uses rootless Podman. The x86-64 image includes Tectonic and pre-cached layout resources.

| Service | Purpose | Host ports | Data |
| --- | --- | --- | --- |
| `app` | FastAPI, React static build, APScheduler, local PDF rendering | `127.0.0.1:8000:8000` only | DB credential secret and `artifacts:/data/artifacts` |
| `db` | PostgreSQL 17 | None | `pgdata:/var/lib/postgresql/data`; DB credential secret |
| Codex runner (rootless Podman only) | Pinned official Codex CLI, subscription assessments and CVs, offline tests and account commands | None | Disposable CLI home, dedicated Podman volume for subscription credentials |
| Codex TLS helper (temporary rootless Podman container) | Restricted HTTPS tunnels for account checks, sign-in and assessment | None | Socket volume only |

Build the frontend in a Node build stage; copy only compiled assets into a slim Python/Debian runtime alongside pinned Python dependencies. Use a separate lean runner image. The build verifies the official Tectonic 0.17.0 Linux x86-64 binary by SHA-256, downloads its support files and runs an offline compilation without privileges. The first build requires GitHub, Tectonic resource servers and package registries. See [CV workflow](CV_WORKFLOW.md). Use official PostgreSQL image and pinned major/patch tags (review changes before upgrading); a new major may change storage paths and needs a migration/restore plan.

Use the internal Docker network for app/db. The [Codex bridge](AI_INTEGRATION.md#live-assessments) uses two anonymous pipes. The runner has no external interface, published port, engine socket, shared host directory or database access. The regular app accepts reviewed assessments while `bash scripts/codex-bridge.sh --live` runs. Test modes are confined to the isolated Compose project. The separate [account launcher](AI_INTEGRATION.md#authentication-in-rootless-podman) temporarily starts a credential-free TLS helper using Podman's rootless pasta network. It requires no changes to Compose or host security settings.

The application container can serve SPA and API on the same port; route API and artifacts before SPA fallback. Inside the container Uvicorn listens on 0.0.0.0; publish only on host IPv4 loopback. No host networking, implicit all-interface ports or public reverse proxy.

## Configuration and security

Run `sh setup.sh` from the repository root before the first start. The script copies the defaults in `.env.example`, sets `APP_UID` to the non-root Linux user ID and generates a random database password in `secrets/db_password`. Compose mounts the file read-only. The UID must be able to read the file because local [file-backed secrets](https://docs.docker.com/compose/how-tos/use-secrets/) retain host permissions. Keep the directory private (0700) and the files owner-only (0600). When overriding `DB_PASSWORD_FILE`, provide an equivalent private file. Preserve these settings and the password when reusing `pgdata`.

Accepted Host values are `127.0.0.1:8000` and `localhost:8000`. An Origin header, if present, must match the HTTP origin of that Host. Mutations require the matching Origin, `Content-Type: application/json`, `X-JobFinder-Request: 1` and a declared body size up to 2 MB. The browser supplies the Origin and Content-Length headers automatically.

- `.env.example` documents non-secret settings and secret paths. Keep the database password in a read-only Compose secret. Codex credentials must stay inside Podman. Never mount `~/.codex` or host project files in the runner. A future deployment-level `AUTO_SUBMIT_ALLOWED` flag defaults to false and must also be true for DB opt-in policies to take effect.
- Run app and runner as non-root users, with minimal capabilities, no privilege escalation, an init process, bounded CPU/memory/PIDs, read-only root filesystem where supported, temporary writable directories, and named writable storage. Preserve PostgreSQL image's expected startup behavior; restrict DB access and do not publish its port.
- Use validated origin/Host headers for local browser API (allow exact loopback origin, no wildcard CORS), no cross-origin mutation, require JSON + a custom same-origin mutation header; permit correct local development origin only in an explicit override. Block DNS rebinding attempts and avoid exposing state-changing GET routes. Do not trust any arbitrary URL from jobs: HTTPS, authorized source hosts, revalidate redirects and resolved addresses; reject loopback, link-local, private/reserved addresses and cloud metadata; bounded response size/time. Manual URL imports save links and pasted text without fetching unverified hosts.
- Escape generated LaTeX values and restrict Jinja interpolation to validated data and non-executable filters (sandbox environment, strict undefined). Never render user/external data as Jinja code. Only an owner-reviewed template is trusted; edited TeX is powerful and Tectonic's `--untrusted` is not a universal filesystem sandbox. Use `tectonic --untrusted --only-cached` with a trusted pre-fetched bundle, no shell escape, bounded runtime, sanitized paths and private temp directory. Test that malicious job strings cannot introduce TeX commands. If arbitrary untrusted templates are ever supported, use a separately isolated offline renderer with no secrets or DB access; not an MVP feature.
- Codex runner is treated as high-risk execution infrastructure. Enforce the safety gate in [AI integration](AI_INTEGRATION.md); do not add privileged flags to make its sandbox work. Redact logs and disable persistent prompt/session traces where supported; confirm volume contents and data retention behavior with the pinned version. The provider may process data remotely; disclose to owner.
- Use `.gitignore`/`.dockerignore` excluding `.env`, secret files, auth caches, personal profiles, generated artifacts, PDFs, backups, local data, dependency directories and build caches. Use fictional samples only. File exports and backups contain personal information; keep private, not attached to the public repository.

## Startup and health

- `db`: `pg_isready` configured for the intended DB/user; Compose waits for healthy DB using `depends_on: condition: service_healthy`.
- `app`: startup runs `alembic upgrade head` once before launching one Uvicorn worker. Fail startup if migration fails; do not call `create_all` on every start. Readiness verifies DB connectivity and expected schema; liveness verifies process. Use readiness healthcheck, e.g. Python standard-library HTTP request to `/health/ready` so curl need not be installed.
- The Podman runner checks isolation before its startup handshake. App readiness is independent of the launcher and authentication. No CLI is invoked by a health check.
- On startup after shutdown or crash, mark incomplete background records interrupted and re-create only the next scheduled occurrence; uncertain sending attempts are reconciled manually. Set graceful stop timeout sufficient for child-process termination. No multi-worker scaling with this scheduler design.

## Local commands

Run from the repository root. Rebuild after editing source files or tests.

```bash
# First start
sh setup.sh
docker compose up -d --build --wait
docker compose ps
docker compose logs --tail=100 app
docker compose exec -T app alembic current
docker compose exec -T app python -m unittest discover -s tests -p test_foundation.py -v

# Stop without removing containers or data
docker compose stop

# Resume
docker compose start

# Rebuild application after changes
docker compose up -d --build --wait app

# Remove containers and project networks, preserve named volumes
docker compose down
docker compose up -d --wait
```

To verify persistence, compare the results of the following command before and after the down/up cycle. Both the cluster ID and revision should stay the same.

```sh
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT system_identifier, version_num FROM pg_control_system(), alembic_version"'
```

If readiness fails, inspect `docker compose ps` and the app logs. Check secret ownership, database settings and the packaged migration version before restarting. Never reset a volume to fix a failed migration.

**Destructive reset requires a verified backup and explicit decision.** `docker compose down --volumes --remove-orphans --rmi local` removes project-owned named and anonymous volumes, including profiles, job history and generated CVs. External volumes, Podman storage, local secret files and host backups remain separate. Do not run this for routine rebuilds.

## Isolated integration tests

After setup, run these commands from the repository root with a separate Compose project name. The override uses [Compose merge tags](https://docs.docker.com/reference/compose-file/merge/) tested with Compose 5.8.1, removes the host port and puts the test database and CV files on tmpfs. The test build includes pypdf for text extraction. The override starts tests.fixture_app with a synthetic Greenhouse adapter. Write tests require both the test database name and the override flag. The application in the normal stack uses the real connector. The frontend tests and type check run during the image build when frontend inputs change.

```sh
docker compose -p jobfinder-phase3-test -f compose.yaml -f compose.test.yaml up -d --build --wait
docker compose -p jobfinder-phase3-test -f compose.yaml -f compose.test.yaml exec -T app python -m unittest discover -s tests -v
docker compose -p jobfinder-phase3-test -f compose.yaml -f compose.test.yaml down
```

## PostgreSQL and artifact backups

Phase 5 stores profile, job, template, board, search, assessment and CV revision records in PostgreSQL. Back up the artifacts volume with the database. Stop the bridge before maintenance. Skip future submission steps. Keep the Podman authentication volume separate and use personal sign-in on a fresh host.

Use PostgreSQL's bundled `pg_dump`/`pg_restore` clients from the same pinned image. The DB service will set `POSTGRES_USER` and `POSTGRES_DB` to its configured local values (password via secret). A consistent personal backup should contain both the database archive and artifact volume; stop app to avoid concurrent writes or wait for current work to finish. Do not back up auth files by default; reauthenticate after restore.

Example with one consistent backup timestamp/path:

```bash
umask 077
mkdir -p backups
docker compose stop app
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/jobfinder.dump
docker compose run --rm -T --no-deps --entrypoint tar app -C /data/artifacts -czf - . > backups/artifacts.tar.gz
docker compose exec -T db pg_restore -l < backups/jobfinder.dump
tar -tzf backups/artifacts.tar.gz
docker compose start app
```

Save each backup pair under a new private dated directory in regular use; check command exit codes, archive listings and file sizes before proceeding. Store backups outside Docker and version control; encrypt/protect as needed. The example uses host tar only to inspect an archive; all app dependencies remain containerized.

Restore into a **fresh empty project/database and artifact volume**, not the running original. Preserve the existing stack/backup until validated. Recreate roles/DB settings with Compose; use a compatible application/database version. Start only the fresh DB (with separately configured project name/port if testing alongside original) before app migrations; then:

```bash
docker compose up -d db
# Wait for db health before restoring.
docker compose exec -T db sh -c 'pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backups/jobfinder.dump
docker compose run --rm -T --no-deps --entrypoint tar app -C /data/artifacts -xzf - < backups/artifacts.tar.gz
docker compose up -d app
```

Restore only trusted backups with expected relative paths; ensure correct artifact volume ownership. Validate DB schema, profile and history, artifact counts and PDF previews. Reauthenticate Codex. Before starting the restored app, ensure the deployment-level `AUTO_SUBMIT_ALLOWED=false` override is in effect (the default). Reset/revoke imported automatic policies and explicitly re-confirm them before re-enabling sending. In-place destructive restoration is not the default workflow.

## Verified references

- [Docker Compose startup order and health](https://docs.docker.com/compose/how-tos/startup-order/)
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [Docker Compose down](https://docs.docker.com/reference/cli/docker/compose/down/)
- [PostgreSQL 17 pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)
- [Tectonic CLI flags](https://tectonic-typesetting.github.io/book/latest/ref/v1cli.html) and [untrusted compilation](https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html)
- [Alembic migration review](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
