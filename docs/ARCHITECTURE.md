# Architecture

## Decisions

- Use one FastAPI application for domain logic and one PostgreSQL database. Keep modules in one deployable codebase; do not introduce microservices, Redis, Celery, Kubernetes, or event brokers.
- Build the React SPA with Vite in a Docker build stage and serve it from FastAPI (same origin). Use Vite's proxy only in an optional development override.
- Run a single Uvicorn worker in normal use. Start APScheduler and a bounded background task manager in the FastAPI lifespan; use ordinary REST polling for progress, not WebSockets or a distributed queue.
- Run only the Codex adapter in rootless Podman. The owner approved this exception after the Docker sandbox failed and the same image passed the Podman isolation probe. A [local launcher](AI_INTEGRATION.md#live-assessments) connects the two processes over anonymous pipes. No database, CV files, host workspace or engine sockets in the runner. The application and PostgreSQL stay in Docker Compose after the [single-engine trial](DEPLOYMENT.md#rootless-podman-compatibility-and-rollback). For [account operations and inference](AI_INTEGRATION.md#authentication-in-rootless-podman), an ephemeral Podman helper enforces the destination allowlist outside the runner. The helper never mounts the credential store.
- Use synchronous SQLAlchemy 2.x sessions scoped to a request or short background operation. Run blocking I/O off the event loop. Commit per batch/item; never hold a DB transaction across a network or AI call.

## Components

```mermaid
flowchart LR
    B["Browser: React SPA"] -->|"HTTP loopback only"| A["FastAPI: modular monolith"]
    S["APScheduler + task manager"] --> A
    A --> P["PostgreSQL"]
    A --> F["Authorized source connectors"]
    F --> E["Public job boards / permitted feeds"]
    A --> C["CodexProvider"]
    C --> R["Isolated Codex runner"]
    R --> O["OpenAI / Codex"]
    A --> T["Jinja2 + Tectonic"]
    T --> V["Generated files volume"]
    A -.-> X["Authorized submission adapter (future)"]
```

The backend owns all state and decisions; neither the runner nor an LLM owns search, file, application, or database access.

| Module | Responsibility |
| --- | --- |
| `profile` | Singleton profile, preferences, verified facts, template and revisions |
| `sources` | Connector registration, employer/board settings, discovery, normalized postings, availability checks |
| `jobs` | Deduplication, listing provenance, ranking/filtering, job tracking |
| `search` | Manual/scheduled runs, cancellation, progress and bounded execution |
| `ai` | Provider contract, validated assessments and CV content drafts |
| `resumes` | Versioned CV content, template rendering, PDF generation, preview and download |
| `applications` | Manual tracking, dates, CV selection and append-only history |
| `core` | Config, DB/session, lifecycle, logging, shared errors |

Target directory layout. The current application includes the SPA, core, profile, jobs, sources, search, assessment, CV and application modules, migrations and tests. Discovery covers Greenhouse, Lever and Ashby alongside manual import. Other modules are deferred.

```text
frontend/src/{api,components,features,pages}/
backend/app/{core,profile,sources,jobs,search,ai,resumes,applications}/
backend/alembic/
backend/tests/
runner/                 # Small internal Codex adapter
backend/app/resumes/render.py  # Trusted ATS layout and offline Tectonic rendering
docs/
compose.yaml
.env.example
```

Each feature owns its routes, domain/service logic, schemas, and persistence models where useful. Shared DB infrastructure and dependency injection are sufficient; do not add generic repository layers for simple CRUD.

## Assessment workflow

A user selects one saved job, reviews its reduced input, then explicitly requests assessment. FastAPI checks the revision hash and cache. A single worker persists progress and sends the bounded request through the local bridge. The runner checks the subscription, applies the fixed schema and returns evidence references. FastAPI validates the response, scores it locally and saves the result. Closing the launcher disables new assessments. History remains available.

### Reviewed batches

A manual selection of at most five jobs reserves the same single worker used for individual assessments and CV operations. The browser previews local inputs, then submits hashes and a call cap with explicit consent. Each item rechecks eligibility for processing and cache state before inference. A shared cancellation event stops the active runner operation and subsequent calls. Completed evaluations commit independently. The latest progress is volatile and never resumes on restart. See [batch assessments](AI_INTEGRATION.md#batch-assessments).

## Search workflow

The diagram includes a future opt-in assessment loop. The current application keeps model requests separate from discovery and scheduling.

```mermaid
sequenceDiagram
    participant U as User / Scheduler
    participant A as FastAPI
    participant W as Background task manager
    participant C as Source connectors
    participant D as PostgreSQL
    participant I as AI runner
    U->>A: Start search
    A->>D: Create queued run (unique active run)
    A->>W: Schedule work
    A-->>U: Return run ID
    W->>C: Fetch permitted pages / boards
    C-->>W: Postings and per-source results
    W->>D: Normalize, filter, upsert listings
    loop Newly found or outdated assessments, within budget
        W->>I: Minimal profile facts + job description
        I-->>W: Structured response
        W->>D: Validate and persist assessment + progress
    end
    U->>A: Poll run status or request cancellation
    A->>W: Set cancellation flag
    W->>D: Final state and retained results
```

- Save the profile version, source configuration snapshot, time budget and counts for each run. Filter Costa Rica locations, including remote work explicitly available to residents; unfamiliar eligibility stays unknown rather than assumed.
- APScheduler 3.x uses `MemoryJobStore`, one cron job in `America/Costa_Rica`, `coalesce=True`, `max_instances=1`, and a short finite misfire grace (proposed 30 seconds). Persist settings, not scheduled occurrences. Recreate the *next future occurrence* on startup or settings change; never enqueue missed daily runs. Skip the scheduled run if a manual run is active.
- Use a shared active-run guard plus a DB partial unique index. Poll every 2 seconds while active; show phase, per-source progress, discovered/new/updated/analyzed/failed counts; do not invent a percentage when the denominator is unknown.
- Cancellation is cooperative between items, plus timeouts/cancellation for HTTP and AI processes. Retain completed work; no new work after cancellation. On shutdown, stop scheduling, cancel active work; on startup mark abandoned queued/running/cancelling records interrupted instead of replaying them.
- Source or AI failures are isolated. Keep discovered jobs even without AI. A source error never means its entire catalog closed. An interrupted or timed-out run can be started again manually.

## Connector strategy and feasibility

A discovery connector accepts a validated board configuration and search context, returns normalized listing records and fetch diagnostics, and optionally verifies availability. A separate submission capability is required; discovery permission never implies submission permission. Prefer documented endpoints or explicitly permitted feeds; respect terms, robots guidance, retention rules, rate limits, and pagination. Use timeouts, bounded concurrency and backoff; stop on access restrictions, sign-in or anti-bot challenges. Do not bypass them.

On 2026-12-28 the pilot read the public Greenhouse board once in Compose. No credentials or candidate data were used. The [source review](SOURCES.md) covers the expanded catalog and manual Costa Rican sources. The frontend stores only verified board links and settings. The backend continues to validate board tokens and enforce review. Optional title-based filters are local query hints and never affect model evidence. Public GET access does not imply authorization to retain or redistribute content.

The three board adapters share fixed HTTPS endpoints and a bounded transport. It checks public IPs before connecting, pins the chosen address for that connection, validates the TLS hostname, and rejects redirects. The adapter caps each response at 8 MiB and 5,000 postings, requires JSON and checks the reported total when present. HTTP reads have a six-second socket timeout and a twelve-second elapsed-time check during streaming. Requests are sequential with no immediate retry. A rate limit creates a persistent cooldown using Retry-After or a 15-minute fallback. Access denials, redirects and unexpected content types disable the board.

The worker records the chosen boards and profile revision, then fetches each board outside a DB transaction. It converts description HTML to plain text and checks the location label locally. Prospect forms, unmatched locations and repeated IDs in the response count as filtered. It commits batches of up to 25 records. Cancellation is cooperative between postings and after an in-flight read. Board errors preserve completed work. Only complete Lever and Ashby reads update board availability. Each saved result can be assessed individually and used for a CV.

| Source | Discovery proposal | Submission feasibility |
| --- | --- | --- |
| [Greenhouse](https://docs.greenhouse.io/job-board.html) | First implementation: public Job Board GET endpoints by employer board token. | POST requires board API credentials; hosted application link only unless employer explicitly authorizes integration. |
| [Lever](https://github.com/lever/postings-api) | Public Postings API by employer site slug; global endpoint only. | Application create requires an API key and rate-limit handling; hosted form is default. |
| [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | Public published-job endpoint by board name. | [Application submit](https://developers.ashbyhq.com/reference/applicationformsubmit) requires `candidatesWrite`; employer authorization needed. |
| [Indeed](https://docs.indeed.com/legal-terms/developer-agreement) | No general job-seeker search API confirmed; partner access is purpose-specific. Disabled pending allowed integration. | Manual link; no automation promised. |
| [Computrabajo Costa Rica](https://cr.computrabajo.com/avisolegal/) | Public portal exists; automated access/API permission not verified (legal-page access presented a robot check during research). Manual import only pending permission. | Manual link only. |
| [ANE](https://www.ane.cr/) / [Brete](https://www.brete.cr/) | Official employment portal; ANE-to-Brete transition noted. No documented public discovery API verified. Treat as one source family; verify current official entry point and access terms. | Manual portal flow. |
| [Dirección General de Servicio Civil](https://www.dgsc.go.cr/ingreso.html) / [vacancy portal](https://vacantes.dgsc.go.cr/) | Official listings and announcements; audit allowed feed/page access first. No verified public API. | Manual flow until an authorized mechanism and eligibility rules are established. |
| [PIEP](https://piep.dgsc.go.cr/PuestosVacantes) | Official public vacancy information; internal promotion and other non-open vacancies may appear. Only confirmed external competitions are actionable; unknowns require review. No verified public API. | Manual portal flow. |
| [Google Jobs](https://developers.google.com/search/docs/appearance/structured-data/job-posting) | Google Search documentation explains publisher markup, not a general Google Jobs retrieval API. The [Indexing API](https://developers.google.com/search/apis/indexing-api/v3/using-api) is for site owners, not job search. Require a licensed/authorized search mechanism before enabling. | Follow employer link; no Google submission connector. |
| Employer / public institution portals | Maintain a user-selected registry of board IDs and official URLs. Add adapters only after reviewing their published API or other explicit permissions. No generic arbitrary crawler. | Source-specific review and authorization. |

The selected registry determines coverage. Only configured and reviewed sources can participate in manual and scheduled discovery. Unverified portals remain manual. Do not infer employer links, jobs or openings using AI.

Normalize source ID, URLs, employer, title, location/remote eligibility, original description, explicit requirements, published/closing dates when available, and fetch timestamps. Store provenance. Verify links with bounded, safe requests only where allowed. A successful HTTP status alone does not prove that a vacancy is open; 403/429/timeouts mean unknown, not closed. Confirm closure from authoritative endpoint/explicit expired text or passed deadline, or a complete successful board refresh that authoritatively establishes removal. See [Database](DATABASE.md) for deduplication.

## CV and application workflow

```mermaid
flowchart TD
    J["Selected vacancy + saved profile revision"] --> A["Validated AI draft"]
    A --> T["User review / edit structured CV"]
    T --> L["Jinja2 escaped LaTeX"]
    L --> P["Tectonic PDF"]
    P --> V["Browser preview / download"]
    V --> M["Open official link; record manual status"]
    V --> G{"All submission gates pass?"}
    G -->|No| Q["Pending review"]
    G -->|Yes| S["Authorized connector only (unavailable)"]
    S --> H["Record confirmed or uncertain outcome"]
```

The [CV workflow](CV_WORKFLOW.md) uses the same bounded background worker as assessments. A fresh generation reuses current requirement excerpts when available and returns a draft for review. The single-column ATS template is bundled with the renderer. AI outputs structured content referring to profile facts, not TeX, executable commands, or application actions. User may edit the structured draft and owner-controlled template; render each revision with a fixed Jinja environment, LaTeX escaping, and Tectonic restrictions. Only owner-authored/reviewed templates are trusted; never compile TeX from job descriptions or AI. Preview and download original PDF bytes. Re-render after edits; retain the last successful revision on failure.

Manual tracking stays local. Opening the original link is a browser action. Saving records a user-reported state and a snapshot in PostgreSQL. It can reference any rendered CV for that job, including an older revision used at the time. Approval and submission are separate decisions. The job board label remains independent. Application notes never enter AI input.

Submission review is local and user-initiated. Sources reuses the board catalog, registered employer IDs and search history. A reviewed read permission never grants permission to submit. The [Greenhouse job board API](https://docs.greenhouse.io/job-board.html) requires a key for POST. [Lever](https://github.com/lever/postings-api) requires an administrator-issued key and [Ashby](https://developers.ashbyhq.com/reference/applicationformsubmit) requires `candidatesWrite`. No such authorization is configured. Manual portals require personal review. There is no live adapter, scheduled send, browser automation or model tool for submissions.

The [local review API](API.md#local-submission-review) binds confirmations to the exact job, employer, policy versions, current assessment and evidence, selected CV and declaration text. Ambiguous requirements, missing facts, a low score, stale or unapproved CV, unavailable PDF, prior attempts and unknown availability block progression. The owner must verify completeness against the original posting. A changed scope requires fresh review.

Only tests exercise the internal adapter protocol. They commit a unique reservation, recheck the [mandatory gates](REQUIREMENTS.md) immediately before dispatch and require an explicit acceptance reference for the correct job. Interruption or ambiguous delivery blocks retries. Enabling a real channel would require separate authorization, a tested contract for permissions, externally open jobs, all questions, attachments, signatures and receipts, fresh owner consent and a manual reconciliation procedure.

## References

- [APScheduler 3.x user guide](https://apscheduler.readthedocs.io/en/3.x/userguide.html)
- [SQLAlchemy 2.x session basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
- [FastAPI lifespan guide](https://fastapi.tiangolo.com/advanced/lifespan/)
- [Vite build guide](https://vite.dev/guide/) and [Tailwind CSS Vite integration](https://tailwindcss.com/docs/installation/using-vite)
