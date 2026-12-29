# JobFinder AI

A personal, local-first job search assistant for Costa Rica.

**Phase 4 (Codex assessment)** runs locally with React, FastAPI, PostgreSQL, Alembic and APScheduler. The optional runner sends only reviewed assessment inputs to OpenAI. All other features work with the [bridge disconnected](http://localhost:8000/api/v1/ai/status).

## Available now

- **Jobs** opens the job board. Select **Import job**, paste the original public HTTPS posting link and its text, then enter the title and employer. The app does not visit the link. Reimporting the same listing updates it and preserves tracking status and the first link. Open a job title to change its local status. Availability stays unknown until independently verified.
- **Job fit** in a job's details shows the score, source excerpts, cited evidence, unknowns and assessment history. Use **Filters** to set a minimum score or choose **Best fit first**.
- **Discover** searches selected Greenhouse boards. It shows progress, cancellation, run history, per-board results and daily scheduling. No boards are preconfigured and the schedule starts disabled.
- **Profile** stores contact details, summary, work experience, education, certifications, skills, projects, languages and preferences. Save each section before switching. Confirm only accurate records. Editing a confirmed fact clears its confirmation. Earlier revisions stay in the local database.
- **CV templates** saves reviewed LaTeX as text. Open a version to edit a copy or make it active. No template is supplied or selected by default.
- **System status** checks the application and database on entry and on **Refresh**.

## Find jobs with Greenhouse

1. Open **Discover → Boards**. Add the employer name and public board token from its Greenhouse jobs page. Supply only the token, never a URL, password or API key.
2. Review the employer's terms, access and retention rules. Only if automated reads and local storage are permitted, confirm the checkbox and select **Check board**. The check tests connectivity. Permission remains your responsibility.
3. Select **Enable**, then **Start search**. The app requests published listings from the [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html). No profile fields are sent. Use **Cancel search** to stop after the current operation. Completed results remain in **Jobs**.
4. Review **History** for failures. Under **Jobs → Filters**, choose **Greenhouse** to see discovered listings. The pilot matches explicit Costa Rica locations and worldwide remote labels. It skips ambiguous remote locations, including region-only labels. Check actual eligibility on the original posting.
5. Optionally open **Schedule**, choose the Costa Rica time, enable daily search and save. The app must be running. A missed occurrence is skipped. You can disable a board without losing previous results.

## Assess a job with your Codex subscription

After [building and checking the rootless runner](docs/AI_INTEGRATION.md#rootless-podman-probe) and [signing in personally](docs/AI_INTEGRATION.md#authentication-in-rootless-podman), start the regular stack and run the bridge in a separate terminal.

```bash
docker compose up -d --build --wait
bash scripts/codex-bridge.sh --live
```

1. Wait for `Codex bridge ready.` Keep the terminal open. The bridge accepts up to ten requests in the first eleven minutes. Stop it with Ctrl+C when finished. Restart it for another session. Never paste account codes or tokens into JobFinder or chat.
2. Confirm accurate facts under **Profile**. Open an imported or discovered vacancy, then choose **Job fit → Refresh → Review assessment data**. Check the job text and every fact for sensitive information before selecting **Send to Codex**. Use **Discard** to leave without sending. Discovery and scheduled searches never send your profile.
3. Review mandatory and desirable requirements and expand each item for evidence. Use **Cancel** to stop active work. Already submitted input may have consumed quota. Profile and job changes mark past assessments outdated. **Review for reassessment** allows a new request.
4. When the bridge is stopped, `sh scripts/codex-account.sh usage` checks subscription windows without inference. Check account billing settings separately. JobFinder has no paid fallback. See [limits and safeguards](docs/AI_INTEGRATION.md#live-assessments) and the [ten-case results](docs/CODEX_PILOT.md).

## Planned scope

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
| Runtime | Docker Compose for the application and database, rootless Podman for the isolated Codex runner |

All dependencies run in containers. Use Docker Engine 28+ with the Compose plugin on Linux. The application publishes one loopback port. There are no user accounts.

## Quick start

From the repository root as your regular user, run

```sh
sh setup.sh
docker compose up -d --build --wait
docker compose ps
```

Open [JobFinder AI](http://127.0.0.1:8000) or [localhost](http://localhost:8000). Times use Costa Rica local time. The initial job board is empty. No source access, AI account or TeX installation is needed.

Setup creates a private `.env` and `secrets/db_password` only if missing. Keep them with the database. PostgreSQL reads its initial password during volume initialization. Replacing the file later will break authentication.

Check the running stack without changing your records. See [isolated integration tests](docs/DEPLOYMENT.md#isolated-integration-tests) for the full suite.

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
- [OpenAI proposal](docs/OPENAI_PROPOSAL.md) covers estimated costs and acceptance tests for an optional provider.
- [Deployment](docs/DEPLOYMENT.md): container lifecycle, security, and persistence.
- [Roadmap](docs/ROADMAP.md): implementation sequence and acceptance criteria.

## Working conventions

Source code, comments, documentation, tests, commit messages, and UI labels are in English. CVs support English and Spanish; source content stays in its original language when needed. Developer-to-owner communication is in Spanish. Do not use emojis in code, comments, or documentation.

Keep modules small, use explicit typed interfaces, favor integration tests for core flows, and update these documents when behavior changes. Never commit personal profile records, generated CVs, tokens, credentials, backups, or real application evidence. Use fictional fixtures.
