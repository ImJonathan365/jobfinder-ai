# Deployment

## Compose topology

Use Docker Engine 28+ and the Compose plugin on Linux. No Python, Node, LaTeX, PostgreSQL, or Codex installation on the host is required.

The application uses Docker Compose for `app` and `db`. The multi-stage Dockerfile builds the SPA using Node 24.24.0 and installs the backend in a Python 3.13.18 virtual environment. It runs the frontend tests and type checks during the build. It uses `npm ci` with `frontend/package-lock.json` and `uv sync --locked` with `backend/uv.lock`. PostgreSQL 17.12 uses the named `pgdata` volume and an internal network shared only with the app. APScheduler 3.11.4 runs inside the single Uvicorn worker. The optional assessment runner uses rootless Podman. The x86-64 image includes Tectonic and pre-cached layout resources.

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

Run `sh setup.sh` from the repository root before the first start. The script copies the defaults in `.env.example`, sets `APP_UID` to the non-root Linux user ID and generates separate random database passwords in `secrets/db_password` and `secrets/test_db_password`. Compose mounts the file read-only. The UID must be able to read the file because local [file-backed secrets](https://docs.docker.com/compose/how-tos/use-secrets/) retain host permissions. Keep the directory private (0700) and the files owner-only (0600). When overriding `DB_PASSWORD_FILE`, provide an equivalent private file. Preserve these settings and the password when reusing `pgdata`.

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

For daily use, run `sh jobfinder.sh start` from the repository root. It runs setup, starts Compose, waits for health and prints the local address. Run `sh jobfinder.sh status` to check both services and the bridge. Starting the app does not start Podman or call the model. Rebuild explicitly after changing source files or tests.

After [personal sign-in](AI_INTEGRATION.md#authentication-in-rootless-podman), run `sh jobfinder.sh ai` in a separate terminal when needed. Wait for the ready message. Close that session with Ctrl+C before stopping or backing up. The runner exits on disconnection and has no published port. The optional AI session never starts on boot. `sh jobfinder.sh stop` stops both Compose services, leaving containers and named volumes in place. The underlying Compose commands are below.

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

**Resource removal.** Close the AI terminal. Check `podman ps` and `docker compose ps`. Use `docker compose down` to remove the current project's containers and networks. Verify with `docker compose ps -a` and `docker volume ls`. The app image, named volumes, Podman account, local secrets and backups survive. Separate projects can have similarly named resources. Never use a system-wide prune.

**Destructive reset.** Verify a trusted restore first. Check the exact project and both volumes with `docker compose config --volumes` and `docker compose --dry-run down --volumes`. The dry run may print “Removed” for simulated actions. Only with explicit owner approval for permanent deletion would `docker compose down --volumes` remove that project's database and CV volumes. This does not remove Podman credentials or host files. No launcher performs this reset.

## Isolated integration tests

Run `sh setup.sh` once after upgrading to create the test password without replacing the main secret. The test override uses `TEST_DB_PASSWORD_FILE` and must never reuse the main password. Run these commands from the repository root with a separate Compose project name. The override uses [Compose merge tags](https://docs.docker.com/reference/compose-file/merge/) tested with Compose 5.8.1, removes the host port and puts the test database and CV files on tmpfs. The test build includes pypdf for text extraction. The override starts tests.fixture_app with synthetic Greenhouse, Lever and Ashby adapters. Write tests require both the test database name and the override flag. The application in the normal stack uses the real connectors. The frontend tests and type check run during the image build when frontend inputs change.

```sh
docker compose -p jobfinder-phase8-test -f compose.yaml -f compose.test.yaml up -d --build --wait
docker compose -p jobfinder-phase8-test -f compose.yaml -f compose.test.yaml exec -T app python -m unittest discover -s tests -v
docker compose -p jobfinder-phase8-test -f compose.yaml -f compose.test.yaml down
```

## PostgreSQL and artifact backups

Use `sh jobfinder.sh backup` with both services running, after finishing active work and closing the AI session. The script pauses the app to prevent writes, dumps PostgreSQL, archives the artifacts volume, checks both archive listings and writes SHA-256 checksums. It attempts to restart the app even on failure. Check the exit status and `sh jobfinder.sh status`. Discard incomplete backup sets. Searches scheduled during downtime are skipped.

Keep all three files in the reported private directory together. The database includes profile history, notes, applications, search and evaluation records. PDF and TeX files include contact details. Checksums detect accidental changes. They provide no encryption or authentication. Protect and encrypt off-device copies. The archive excludes host configuration, database passwords and the Podman session. Keep the original secrets safe. Use personal sign-in when moving to a fresh host.

### Restore to a fresh project

Use a trusted backup, compatible code and PostgreSQL image. On the same host, close the bridge and stop the original services to release port 8000. Keep the original volumes. On a new host run `sh setup.sh` first. Use a new Compose project name and check for existing resources before proceeding. Review any enabled schedules before leaving a recovered app running.

```bash
# From the repository root. Replace the example backup directory.
sh jobfinder.sh stop
(
  set -eu
  backup=backups/REPLACE_WITH_BACKUP_DIRECTORY
  (cd "$backup" && sha256sum -c SHA256SUMS)
  export COMPOSE_PROJECT_NAME=jobfinder-recovery-$(date -u +%Y%m%d%H%M%S)
  echo "Recovery project $COMPOSE_PROJECT_NAME"
  volumes=$(docker volume ls -q --filter "name=^${COMPOSE_PROJECT_NAME}_")
  test -z "$volumes"
  test -z "$(docker compose ps -aq)"
  docker compose build app
  docker compose up -d --wait db
  docker compose exec -T db sh -c 'pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$backup/jobfinder.dump"
  docker compose run --rm -T --no-deps --entrypoint tar app --no-same-owner --no-overwrite-dir -C /data/artifacts -xzf - < "$backup/artifacts.tar.gz"
  docker compose up -d --wait app
  docker compose exec -T app alembic current
  sh jobfinder.sh status
)
```

Check the restored UI, profile, job, assessment, CV preview, both downloads and application events. Compare file digests with known originals. The subshell leaves the recovered project running but restores the original shell environment. Use `docker compose -p RECOVERY_PROJECT down` with the printed name to stop the recovery stack before `sh jobfinder.sh start` on the original. Keep using the recovered project name explicitly if continuing from it. Never restore into a partially populated database. See the [MVP recovery drill](MVP_VERIFICATION.md).

## Rootless Podman compatibility and rollback

Keep Docker 29.10.2 with Compose 5.8.1 for the application and PostgreSQL. Keep Podman 6.2.1 rootless for Codex. The [Podman Compose wrapper](https://docs.podman.io/en/latest/markdown/podman-compose.1.html) selected the installed Docker Compose provider. The lab used a temporary owner-only [Podman service socket](https://docs.podman.io/en/latest/markdown/podman-system-service.1.html). Neither engine socket was mounted in the application, database or runner. Never expose the engine API over TCP.

**Build blocker.** In the isolated experiment the provider automatically started a [BuildKit container](https://docs.docker.com/build/builders/drivers/docker-container/) with `Privileged=true` inside rootless Podman. The helper was stopped and removed after inspection. Its state volume was later verified as a project-only cache and removed with owner approval. Do not repeat this build path. No host security setting changed. A compliant single-engine build has not been demonstrated.

**Runtime results.** The lab loaded prebuilt local Docker images into Podman and used an isolated project with build disabled, pull disabled, separate named volumes and only loopback port 18008. The default file secret was unreadable by the remapped application UID. The test used a separate 0600 copy of a synthetic secret owned by UID 1000 inside the rootless namespace. Do not make the production password world-readable or change its ownership. The application had zero effective capabilities, no-new-privileges, seccomp, a read-only root filesystem and a 512 MiB limit. The database network was internal. Both health checks passed. The pre-migration lab passed 56 backend and eight simulated bridge tests, including Tectonic PDF generation. Restart and a restore to a second project preserved table counts and file digests. The extra secret handling and unresolved build path outweigh the benefit of consolidating engines.

**Conditional migration procedure.** This is a plan only. Obtain approval before changing the main runtime.

1. Verify a non-privileged native build and compatible Compose provider in a fresh rootless project. Resolve private secret ownership and validate the current schema, isolation probes, PDF compilation, localhost binding, resource limits and recovery drill. Keep the authentication volume attached only to the runner.
2. Stop the AI session, pause scheduling, finish writes and take a matched backup as above. Verify checksums. Stop the Docker project without deleting volumes.
3. Restore into new empty rootless volumes using the same PostgreSQL major version and application revision. Use the restore steps above with a verified provider and independent secret. Keep the old project stopped. Compare records, files and health before switching localhost traffic or enabling schedules.
4. For rollback, stop the trial services, preserve any new data and return to the original Docker project with `sh jobfinder.sh start`. If the target accepted writes, reconcile them from a fresh backup before resuming work. Never share a live PostgreSQL data directory between engines.

## Verified references

- [Docker Compose startup order and health](https://docs.docker.com/compose/how-tos/startup-order/)
- [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)
- [Docker Compose down](https://docs.docker.com/reference/cli/docker/compose/down/)
- [PostgreSQL 17 pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)
- [Tectonic CLI flags](https://tectonic-typesetting.github.io/book/latest/ref/v1cli.html) and [untrusted compilation](https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html)
- [Alembic migration review](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
