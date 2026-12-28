# Deployment

## Compose topology

The final application uses Docker Compose only. No Python, Node, LaTeX, PostgreSQL, or Codex installation on the host is required. Require a supported Docker Engine (prefer 28+ for loopback publishing isolation) and Compose v2. Exact compatible image tags, package versions and lockfiles will be chosen and recorded during implementation, not guessed in this design.

| Service | Purpose | Host ports | Data |
| --- | --- | --- | --- |
| `app` | FastAPI, React static build, APScheduler, Tectonic | `127.0.0.1:8000:8000` only | `artifacts:/data/artifacts`; DB credential secret |
| `db` | PostgreSQL (proposed supported 17.x major) | None | `pgdata:/var/lib/postgresql/data` (17.x image); DB credential secret |
| `codex-runner` | Minimal internal operation runner + pinned official Codex CLI | None | `codex-home:/codex-home`; runner authentication secret |

Build the frontend in a Node build stage; copy only compiled assets into a slim Python/Debian runtime alongside pinned Python dependencies and Tectonic. Use a separate lean runner image. Pre-cache the chosen Tectonic support bundle and verify offline rendering. Use official PostgreSQL image and pinned major/patch tags (review changes before upgrading); a new major may change storage paths and needs a migration/restore plan.

Use separate private bridge networks for app/db and app/runner. DB is not connected to the runner network; the backend and runner have necessary outbound access for verified sources/OpenAI. Use internal-only DB network and no host port for internal services. Keep runner RPC authenticated and fixed-purpose; no user-controlled arbitrary requests. Dedicated Docker networks are basic isolation, not a complete outbound allowlist.

The application container can serve SPA and API on the same port; route API and artifacts before SPA fallback. Inside the container Uvicorn listens on 0.0.0.0; publish only on host IPv4 loopback. No host networking, implicit all-interface ports or public reverse proxy.

## Configuration and security

- `.env.example` documents non-secret settings and names/paths of secrets. Local `.env` and secret files are ignored by Git. Use Compose file-backed secrets (mount read-only) for database and internal runner credentials; keep them mode-restricted on the host. Use dedicated named volumes. A future deployment-level `AUTO_SUBMIT_ALLOWED` flag defaults to false and must also be true for DB opt-in policies to take effect; never mount `~/.codex` or host project files in the production runner.
- Run app and runner as non-root users, with minimal capabilities, no privilege escalation, an init process, bounded CPU/memory/PIDs, read-only root filesystem where supported, temporary writable directories, and named writable storage. Preserve PostgreSQL image's expected startup behavior; restrict DB access and do not publish its port.
- Use validated origin/Host headers for local browser API (allow exact loopback origin, no wildcard CORS), no cross-origin mutation, require JSON + a custom same-origin mutation header; permit correct local development origin only in an explicit override. Block DNS rebinding attempts and avoid exposing state-changing GET routes. Do not trust any arbitrary URL from jobs: HTTPS, authorized source hosts, revalidate redirects and resolved addresses; reject loopback, link-local, private/reserved addresses and cloud metadata; bounded response size/time. Manual URL imports save links and pasted text without fetching unverified hosts.
- Escape generated LaTeX values and restrict Jinja interpolation to validated data and non-executable filters (sandbox environment, strict undefined). Never render user/external data as Jinja code. Only an owner-reviewed template is trusted; edited TeX is powerful and Tectonic's `--untrusted` is not a universal filesystem sandbox. Use `tectonic --untrusted --only-cached` with a trusted pre-fetched bundle, no shell escape, bounded runtime, sanitized paths and private temp directory. Test that malicious job strings cannot introduce TeX commands. If arbitrary untrusted templates are ever supported, use a separately isolated offline renderer with no secrets or DB access; not an MVP feature.
- Codex runner is treated as high-risk execution infrastructure. Enforce the safety gate in [AI integration](AI_INTEGRATION.md); do not add privileged flags to make its sandbox work. Redact logs and disable persistent prompt/session traces where supported; confirm volume contents and data retention behavior with the pinned version. The provider may process data remotely; disclose to owner.
- Use `.gitignore`/`.dockerignore` excluding `.env`, secret files, auth caches, personal profiles, generated artifacts, PDFs, backups, local data, dependency directories and build caches. Use fictional samples only. File exports and backups contain personal information; keep private, not attached to the public repository.

## Startup and health

- `db`: `pg_isready` configured for the intended DB/user; Compose waits for healthy DB using `depends_on: condition: service_healthy`.
- `app`: startup runs `alembic upgrade head` once before launching one Uvicorn worker. Fail startup if migration fails; do not call `create_all` on every start. Readiness verifies DB connectivity and expected schema; liveness verifies process. Use readiness healthcheck, e.g. Python standard-library HTTP request to `/health/ready` so curl need not be installed.
- `codex-runner`: local health endpoint checks runner process/CLI availability without spending model usage; status endpoint reports authentication separately. App starts and functions without a logged-in AI provider. Do not make external AI uptime a Compose health prerequisite.
- On startup after shutdown or crash, mark incomplete background records interrupted and re-create only the next scheduled occurrence; uncertain sending attempts are reconciled manually. Set graceful stop timeout sufficient for child-process termination. No multi-worker scaling with this scheduler design.

## Planned commands

Run from the repository root after implementation. These commands are proposed for the planned service names/configuration, not executed or tested during the documentation phase.

```bash
# First start (after creating local .env and secret files)
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 app

# Stop without removing containers or data
docker compose stop

# Resume
docker compose start

# Rebuild application and runner after changes
docker compose up -d --build app codex-runner

# Remove containers and project networks, preserve named volumes
docker compose down --remove-orphans

# Also remove untagged locally built project images where applicable
docker compose down --rmi local --remove-orphans
```

Start again with `docker compose up -d` after `down`. Named DB, artifacts and runner auth volumes persist. Container writable layers do not. If custom-tagged images remain, inspect with `docker compose images` before teardown and remove only explicitly confirmed project image IDs when desired. Avoid system-wide pruning or commands affecting unrelated projects.

**Destructive reset, only after a verified backup and explicit decision:** `docker compose down --volumes --remove-orphans --rmi local` removes project-owned named/anonymous volumes, including profiles, job/application history, generated CVs and Codex login cache. It does not remove external volumes, local secret files, or host backups. Logout/revoke credentials as appropriate before deletion; disk deletion alone may not revoke remote tokens. Do not run this for routine rebuilds.

## PostgreSQL and artifact backups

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
docker compose up -d app codex-runner
```

Restore only trusted backups with expected relative paths; ensure correct artifact volume ownership. Validate DB schema, profile and history, artifact counts and PDF previews. Reauthenticate Codex. Before starting the restored app, ensure the deployment-level `AUTO_SUBMIT_ALLOWED=false` override is in effect (the default). Reset/revoke imported automatic policies and explicitly re-confirm them before re-enabling sending. In-place destructive restoration is not the default workflow.

## Verified references

- [Docker Compose startup order and health](https://docs.docker.com/compose/how-tos/startup-order/)
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [Docker Compose down](https://docs.docker.com/reference/cli/docker/compose/down/)
- [PostgreSQL 17 pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)
- [Tectonic CLI flags](https://tectonic-typesetting.github.io/book/latest/ref/v1cli.html) and [untrusted compilation](https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html)
- [Alembic migration review](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
