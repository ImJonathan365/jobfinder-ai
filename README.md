# JobFinder AI

A personal, local-first job search assistant for Costa Rica.

**Phase 1 (Foundation)** provides local service status, FastAPI, PostgreSQL and automatic schema migrations.

## Planned scope

- Maintain one professional profile and a reusable LaTeX CV template.
- Discover jobs manually or on a configurable daily schedule, track progress, cancel runs, and avoid duplicates.
- Review vacancies, source links, availability, and AI-generated fit assessments.
- Generate, edit, preview, regenerate, and download a truthful CV as LaTeX and PDF.
- Track applications and optionally submit them through explicitly authorized integrations. Automatic submission is disabled by default and may remain unavailable for particular sources.

The initial product is for one person on one computer. It is not a SaaS platform, a recruitment service, or an unrestricted web-scraping agent.

## Technology

| Layer | Choice |
| --- | --- |
| UI | React, Vite, TypeScript, Tailwind CSS |
| API and business logic | Python, FastAPI, SQLAlchemy 2.x, Alembic |
| Persistence | PostgreSQL |
| Scheduling | APScheduler 3.x, in-process |
| AI | Codex CLI via CodexProvider; other providers deferred |
| CV | Jinja2, LaTeX, Tectonic, browser PDF viewer |
| Runtime | Docker Compose; modular monolith with an isolated Codex runner |

All dependencies run in containers. Use Docker Engine 28+ with the Compose plugin on Linux. The application publishes one loopback port. There are no user accounts.

## Quick start

From the repository root as your regular user, run

```sh
sh setup.sh
docker compose up -d --build --wait
docker compose ps
```

Open [JobFinder AI](http://127.0.0.1:8000) or [localhost](http://localhost:8000). Use Refresh to check application and database health.

Setup creates a private `.env` and `secrets/db_password` only if missing. Keep them with the database. PostgreSQL reads its initial password during volume initialization. Replacing the file later will break authentication.

Check the running stack without changing your records.

```sh
docker compose exec -T app python -m unittest discover -s tests -p test_foundation.py -v
docker compose exec -T app alembic current
```

Use `docker compose down` to stop and remove containers while retaining the database, then `docker compose up -d --wait` to resume. Repeat the build command after changing code.

See [Deployment](docs/DEPLOYMENT.md) for health checks, migration behavior, backups, rebuilding, and safe cleanup.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): boundaries, workflows, and source feasibility.
- [Requirements](docs/REQUIREMENTS.md): functional and quality requirements.
- [Database](docs/DATABASE.md): proposed PostgreSQL schema and relationships.
- [API](docs/API.md): REST contract.
- [AI integration](docs/AI_INTEGRATION.md): provider interface and Codex constraints.
- [Deployment](docs/DEPLOYMENT.md): container lifecycle, security, and persistence.
- [Roadmap](docs/ROADMAP.md): implementation sequence and acceptance criteria.

## Working conventions

Source code, comments, documentation, tests, commit messages, and UI labels are in English. CVs support English and Spanish; source content stays in its original language when needed. Developer-to-owner communication is in Spanish. Do not use emojis in code, comments, or documentation.

Keep modules small, use explicit typed interfaces, favor integration tests for core flows, and update these documents when behavior changes. Never commit personal profile records, generated CVs, tokens, credentials, backups, or real application evidence. Use fictional fixtures.
