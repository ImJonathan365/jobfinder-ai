# JobFinder AI

A personal, local-first job search assistant for Costa Rica. It discovers real job postings from authorized sources, compares them with a professional profile, and creates tailored CVs in English or Spanish.

**Status:** Technical design only. No application code, database, containers, or source integrations have been implemented. Development requires the owner's approval of this documentation.

## Scope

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

All dependencies run in containers. Only Docker Engine and the Compose plugin are required on the host. The application will publish a single loopback URL, `http://127.0.0.1:8000`. No user accounts or external exposure are planned.

## Planned quick start

These commands describe the intended development result; they cannot be run against this documentation-only repository yet.

1. Clone the repository and copy `.env.example` to `.env`. Set local secrets and non-secret settings.
2. Run `docker compose up -d --build`.
3. Configure the Codex runner using the documented sign-in procedure in [AI integration](docs/AI_INTEGRATION.md).
4. Open the local URL, enter a professional profile, choose enabled source boards, and start a search.
5. Review matches, generate a CV, and open the original application link.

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
