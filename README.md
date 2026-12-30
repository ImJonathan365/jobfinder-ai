# JobFinder AI

A personal, local-first job search assistant for Costa Rica.

**JobFinder AI** runs locally with React, FastAPI, PostgreSQL, Alembic, APScheduler and Tectonic. Only explicitly reviewed assessment and CV requests go to OpenAI. Local editing, rendering, downloads and job search work with the [bridge disconnected](http://localhost:8000/api/v1/ai/status).

## Available now

- **Jobs** opens the job board. Select **Import job**, paste the original public HTTPS posting link and its text, then enter the title and employer. The app does not visit the link. Reimporting the same listing updates it and preserves tracking status and the first link. Open a job title to change its local status. Availability stays unknown until independently verified.
- **Job fit** in a job's details shows the score, source excerpts, cited evidence, unknowns and assessment history. Use **Filters** to narrow by work mode, location, professional area and experience or choose **Best fit first**. Unclassified details stay in the results by default. Clear **Include jobs with missing details** for stricter matching. Area and experience use title keywords only. Remote labels distinguish a Costa Rica location, worldwide coverage and unconfirmed eligibility. Always check the original restrictions.
- **Sources** groups the employer catalog, registered boards with activation controls and last search results, and manual portal links.
- **Discover** searches selected Greenhouse, Lever and Ashby boards. It shows progress, cancellation, run history, per-board results and daily scheduling. No boards are preconfigured and the schedule starts disabled.
- **Profile** stores contact details, summary, work experience, education, certifications, skills, projects, languages and preferences. Save each section before switching. Confirm only accurate records. Editing a confirmed fact clears its confirmation. Earlier revisions stay in the local database.
- **Tailor CV** on a job creates an English or Spanish draft with evidence, editing, text and PDF previews, downloads and version history.
- **CV templates** stores reviewed LaTeX versions. Use **Use ATS starter** to customize the built-in one-column layout.
- **Applications** lists manual records by most recent change. Search by job or employer and filter by application status.
- **System status** checks the application and database on entry and on **Refresh**.

## Find jobs in Costa Rica

1. Open **Sources**. Choose one of the [34 verified employer boards](docs/SOURCES.md#employer-catalog) in **Employer catalog** and inspect **Official board**. For a custom board, leave the catalog empty and enter the provider, employer and token. For Lever, an optional exact location limits the search. Keep the San Jose filter for Bluelight to stay within the download budget. Choose **Add board**. Registration saves a local record without contacting the employer.
2. Review the employer's terms, access and retention rules. Only if automated reads and local storage are permitted, confirm the checkbox and select **Check and enable**. The app enables the board after a successful read. Permission remains your responsibility.
3. In **Discover**, select **Start search**. Use **Disable** to stop future reads and **Enable** to resume a previously verified board. The app requests published listings from the reviewed [public board APIs](docs/SOURCES.md). No profile fields are sent. Use **Cancel search** to stop after the current operation. Completed results remain in **Jobs**.
4. Review **History** for failures. Under **Jobs → Filters**, choose a source to see its listings. Discovery matches explicit Costa Rica locations and worldwide remote labels. It skips ambiguous remote locations, including region-only labels. Check actual eligibility on the original posting.
5. Optionally open **Schedule**, choose the Costa Rica time, enable daily search and save. The app must be running. A missed occurrence is skipped. You can disable a board without losing previous results.

Lever and Ashby results show the last successful availability check. Closed listings stay in your history. See **Sources → Manual sources** for official links, including Brete, Servicio Civil and PIEP. For PIEP, verify the specific competition is external before importing. Skip internal or unclear opportunities.

## Assess a job with your Codex subscription

After [building and checking the rootless runner](docs/AI_INTEGRATION.md#rootless-podman-probe) and [signing in personally](docs/AI_INTEGRATION.md#authentication-in-rootless-podman), start the regular stack and run the bridge in a separate terminal.

```bash
sh jobfinder.sh start
sh jobfinder.sh ai
```

1. Wait for `Codex bridge ready.` Keep the terminal open. The bridge accepts up to ten requests in the first eleven minutes. Stop it with Ctrl+C when finished. Restart it for another session. Never paste account codes or tokens into JobFinder or chat.
2. Confirm accurate facts under **Profile**. Open an imported or discovered vacancy, then choose **Job fit → Refresh → Review assessment data**. Check the job text and every fact for sensitive information before selecting **Send to Codex**. Use **Discard** to leave without sending. Discovery and scheduled searches never send your profile.
3. Review mandatory and desirable requirements and expand each item for evidence. Use **Cancel** to stop active work. Already submitted input may have consumed quota. Profile and job changes mark past assessments outdated. **Review for reassessment** allows a new request.
4. When the bridge is stopped, `sh scripts/codex-account.sh usage` checks subscription windows without inference. Check account billing settings separately. JobFinder has no paid fallback. See [limits and safeguards](docs/AI_INTEGRATION.md#live-assessments) and the [ten-case results](docs/CODEX_PILOT.md).

## Assess up to five jobs

1. Select jobs on **Jobs**. Closed jobs are excluded. Choose **Review batch** to prepare local previews. Remove unwanted jobs and check every description and confirmed fact before sharing it.
2. Review the cache count and lower **Maximum new requests** if desired. Zero allows reuse only. Start the subscription bridge in a separate terminal for new requests.
3. Confirm the selection and cap, then select **Start batch**. The app runs one job at a time, skips changed inputs and stops on provider failure. **Cancel batch** interrupts the active job. Completed scores remain available in **Job fit**. An accepted request can still use quota.
4. Return to **Jobs** to follow an active batch. Restarting the server drops pending work and requires fresh consent. Discovery never queues assessments.

## Tailor a CV

1. Confirm your full name and contact record in **Profile**, then confirm the professional records you can substantiate. Only earned certifications are eligible. The renderer adds contact fields locally.
2. Start the bridge as described above for a new draft. Open **Jobs → select a job → Tailor CV**. Choose English or Spanish and the active template or **ATS default**. A current assessment supplies relevant requirement excerpts. Otherwise drafting uses the job description directly. It never requests a new assessment.
3. Choose **Review draft input**. Check the free text for private details before **Send to Codex**. A matching saved version can be reopened without using quota. **Regenerate** requests a fresh draft in that version's language using current profile and job data.
4. Check each translated title and description against the source shown alongside it. Correct, reorder or remove entries. Verify the text before **Save version and render PDF**. The previous version remains available. Edits and layout changes compile locally, including when Codex is offline.
5. Review the saved PDF or switch to text. Use **Download PDF** or **Download LaTeX**. Both files contain personal details. **Approve saved CV** records a local decision only. Nothing is submitted.
6. Supported templates start from the ATS layout. Adjust font size (10–12pt), margins (0.6–1.0in in 0.1in steps) and paragraph spacing (2–8pt). Other LaTeX can be stored for reference. Select **ATS default** if the active source is incompatible.

See [CV security and testing](docs/CV_WORKFLOW.md) for limits, offline rendering and validation.

## Record an application

1. Open **Jobs → select a job → Track application**. **Original posting** opens the source in another tab. Verify the site and submit there yourself if appropriate.
2. Choose the status and its effective date in Costa Rica. For **Submitted**, also enter the submission date. Choose the rendered CV version you used, if any. Check its approval and freshness labels.
3. Add a note and select **Save application**. Earlier notes and CV references stay in **Activity history**. Leave out credentials and sensitive identifiers.
4. Return through **Applications** to record an interview, offer or other change. The job board label is independent. Saving a record never sends anything to the employer or Codex.

There is one record per job. Scheduled discovery does not assess jobs or submit applications.

### Review submission requirements

Open **Track application → Submission review** after saving edits. Under **Automatic submission preferences**, the global switch and each employer start off. Save each separately. Clear a checkbox and save to revoke. The employer threshold starts at 85. Permissions apply to the exact employer record, even when another record has a similar name.

Link a current approved CV, check the original job and evidence, then confirm only statements you verified. **Save local review** records the reasons and keeps an unsent application pending. It preserves previous submission outcomes. **Recent reviews** shows the latest 20 decisions. There is no authorized sending connector. No preference or confirmation sends personal information to an employer. Apply on the official portal and record the result manually.

The initial product is for one person on one computer. It is not a SaaS platform, a recruitment service, or an unrestricted web-scraping agent.

## Technology

| Layer | Choice |
| --- | --- |
| UI | React, Vite, TypeScript, Tailwind CSS |
| API and business logic | Python, FastAPI, SQLAlchemy 2.x, Alembic |
| Persistence | PostgreSQL |
| Scheduling | APScheduler 3.x, in-process |
| AI | Codex CLI via CodexProvider; other providers deferred |
| CV | Jinja2 3.1.6, LaTeX, Tectonic 0.17.0, browser PDF viewer |
| Runtime | Docker Compose for the application and database, rootless Podman for the isolated Codex runner |

All dependencies run in containers. Use Docker Engine 28+ with the Compose plugin on x86-64 Linux. The application publishes one loopback port. There are no user accounts.

## Quick start

From the repository root as your regular user, run

```sh
sh jobfinder.sh start
sh jobfinder.sh status
```

Open [JobFinder AI](http://127.0.0.1:8000) or [localhost](http://localhost:8000). Times use Costa Rica local time. The initial job board is empty. No source access, AI account or TeX installation is needed.

Setup creates a private `.env` and `secrets/db_password` only if missing. Keep them with the database. PostgreSQL reads its initial password during volume initialization. Replacing the file later will break authentication.

Check the running stack without changing your records. See [isolated integration tests](docs/DEPLOYMENT.md#isolated-integration-tests) for the full suite.

```sh
docker compose exec -T app python -m unittest discover -s tests -p test_foundation.py -v
docker compose exec -T app alembic current
```

Press Ctrl+C in the optional AI terminal to disconnect. Run `sh jobfinder.sh backup` while both services are running for a private database and CV archive. Use `sh jobfinder.sh stop` to stop and `sh jobfinder.sh start` to resume. After code changes run `docker compose up -d --build --wait` to rebuild and migrate.

See [Deployment](docs/DEPLOYMENT.md) for health checks, migration behavior, backups, rebuilding, and safe cleanup.

## Documentation

- [Technical review](docs/TECHNICAL_REVIEW.md) covers final checks, security findings and conditional release limits.
- [Architecture](docs/ARCHITECTURE.md): boundaries, workflows, and source feasibility.
- [Requirements](docs/REQUIREMENTS.md): functional and quality requirements.
- [Database](docs/DATABASE.md): proposed PostgreSQL schema and relationships.
- [API](docs/API.md): REST contract.
- [Costa Rica sources](docs/SOURCES.md) covers live results, limits and manual portals.
- [Batch assessments](docs/AI_INTEGRATION.md#batch-assessments) covers consent, limits and recovery.
- [AI integration](docs/AI_INTEGRATION.md): provider interface and Codex constraints.
- [OpenAI proposal](docs/OPENAI_PROPOSAL.md) covers estimated costs and acceptance tests for an optional provider.
- [Deployment](docs/DEPLOYMENT.md): container lifecycle, security, and persistence.
- [MVP verification](docs/MVP_VERIFICATION.md) covers the browser walkthrough, offline tests and recovery drill.
- [Roadmap](docs/ROADMAP.md): implementation sequence and acceptance criteria.

## Working conventions

Source code, comments, documentation, tests, commit messages, and UI labels are in English. CVs support English and Spanish; source content stays in its original language when needed. Developer-to-owner communication is in Spanish. Do not use emojis in code, comments, or documentation.

Keep modules small, use explicit typed interfaces, favor integration tests for core flows, and update these documents when behavior changes. Never commit personal profile records, generated CVs, tokens, credentials, backups, or real application evidence. Use fictional fixtures.
