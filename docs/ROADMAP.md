# Roadmap

## Delivery strategy

Implement vertical slices in order. Each phase must boot through Docker Compose, have tests and user-visible validation before proceeding. Use practical acceptance criteria rather than a large up-front framework. No code is authorized by this design document.

## Version 1.0.0 scope

The owner approved technical closure on 2026-12-29. The current migration is `0008_submission_review`. GitHub publication and tagging remain separate release actions.

| Scope | Delivered |
| --- | --- |
| Phases 1–3 | Local Docker Compose stack, health checks, profile revisions, manual import, deduplication and scheduled discovery with cancellation. |
| Phases 4–5 | Isolated CodexProvider, reviewed assessments, evidence and scoring, English and Spanish CV drafts, editing, versioning, PDF and LaTeX downloads. |
| Phase 6 | Manual application tracking and history, matched backups and verified recovery. |
| Phase 7 and approved improvements | Greenhouse, Lever and Ashby, 34 catalog entries, job filters and consented batches of up to five jobs, one inference at a time. |
| Phase 8 local controls | Sources directory with manual links and search counts, employer consent, global switch, revocation, mandatory evidence, CV integrity, declaration checks, reservation and review history. |

### Remaining limits

- External submission has **no authorized adapter**. The switches default off. Review stays local and the owner applies directly. A future integration must satisfy every release gate below.
- Discovery runs only against explicitly enabled boards. Manual links have no automated collection. Neither search nor scheduling initiates inference. Subscription usage is limited by the account and requires the separate bridge.
- Keep Docker Compose for the application and PostgreSQL and rootless Podman for Codex. The [single-engine trial](DEPLOYMENT.md#rootless-podman-compatibility-and-rollback) did not meet build security requirements.
- Review [Debian advisories](DEBIAN_ADVISORIES.md) before publishing and during maintenance. See [technical verification](TECHNICAL_REVIEW.md) for test coverage and cleanup.
- Phase 9 is optional and outside the approved release scope.

## Verification history

**Phase 1 verification (2026-12-28).** The Compose build passed three frontend tests and the TypeScript check. Five integration tests passed against PostgreSQL. An empty database migrated to `0001_foundation` and retained the same cluster ID and revision row after `down` and a rebuild. Both services became healthy, with only `127.0.0.1:8000` published. Stopping PostgreSQL returned 503 from readiness while liveness stayed at 200. Restarting the database restored readiness. The compiled UI loaded and refreshed against both endpoints in a temporary jsdom container.

**Phase 2 verification (2026-12-28).** Compose migrated an empty test database and upgraded the original cluster from `0001_foundation` to `0002_profile_jobs`. Six frontend tests and twelve integration tests passed, including profile confirmations, stale updates, template history and concurrent imports. A temporary jsdom container exercised the compiled forms, tracking updates and navigation against the isolated stack.

**Phase 3 verification (2026-12-28).** The Greenhouse public board returned 23 records in one read-only Compose check. No live records were imported. Six frontend tests and 21 backend tests passed. An isolated jsdom run checked board setup, cancellation, history and retained results. The real scheduler launched a synthetic run at 00:48 Costa Rica time. The test app was stopped for the 00:49 occurrence and scheduled the next day on startup without replay. The main cluster upgraded to `0003_discovery`.

**Phase 4 isolation decision.** The Docker sandbox denied namespace creation. The approved [rootless Podman probe](AI_INTEGRATION.md#rootless-podman-probe) passed with synthetic credentials. The main application stayed in Docker Compose. See [AI integration](AI_INTEGRATION.md) for the provider decision and isolation checks.

**Phase 4 verification (2026-12-29).** Personal ChatGPT authentication in rootless Podman succeeded. [Ten synthetic cases with the live model](CODEX_PILOT.md) passed backend validation with 29 reference matches, one extra unclear item, no false mandatory positives and no successful injection. The main database upgraded to `0004_evaluations`. The application exposes reviewed, per-job [subscription assessments](AI_INTEGRATION.md#live-assessments), history, evidence, cancellation, current-score filters and sorting. Discovery remains independent of inference.

The build passed TypeScript and six frontend tests. The isolated Compose stack passed 36 backend and six offline bridge tests. A jsdom check against the compiled SPA verified input review and redaction, evidence, uncertainty, scoring, reassessment review and the job board with synthetic data. A restart preserved a successful report and marked an unfinished row interrupted without replay. The regular stack connected to the subscription bridge and returned to disconnected status after shutdown. No personal profile was used in testing.

**Phase 5 verification (2026-12-29).** The [bilingual workflow](CV_WORKFLOW.md) passed 42 backend tests, seven offline bridge tests, six frontend tests and the TypeScript build. The compiled UI in jsdom exercised Spanish drafting, editing, HTML preview, the PDF frame URL, both downloads, approval and cache reuse. Tests extracted accented text in reading order, checked separate letters in common ligatures, blocked unsafe input and preserved a successful PDF after a failed revision. The browser's native PDF viewer and third-party ATS products were not visually tested.

The [two live synthetic drafts](CV_WORKFLOW.md#verification-on-2026-12-29) each produced a one-page PDF and passed text checks without a paid fallback. A separate synthetic pair survived container replacement with private permissions and matching digests. The main database now runs `0005_resumes`. No real applicant data entered the tests.

**Phase 6 verification (2026-12-29).** Manual tracking, dated notes, CV references, searchable records and activity history are available at `0006_applications`. The [MVP release check](MVP_VERIFICATION.md) passed six frontend tests, 46 backend tests and seven offline Podman integration tests. Chromium displayed the saved PDF and exercised the full synthetic workflow. Restart and restoration to a fresh project preserved records and matching files. Routine cleanup removed test services and networks. Destructive reset was simulated only. No automatic submission or unattended assessment is enabled.

**Phase 7 verification (2026-12-29).** The [source review](SOURCES.md) covers global Lever, Ashby, manual Costa Rican portals and sources without verified permission. Four live reads returned 98 records within the requested scopes, including 20 Costa Rica matches. Replaying the same records preserved IDs and original links. Transactions were rolled back. Compose passed 54 backend tests, six frontend tests and the TypeScript build. All seven offline Podman integration tests passed with simulated inference. Chromium checked combined discovery and the PIEP confirmation with fixtures. The main app upgraded to `0007_public_boards` with five read-only checks passing. At that point batch assessment was a proposal.

**Approved follow-up before phase 8 (2026-12-29).** The [employer catalog](SOURCES.md#employer-catalog) includes 34 boards returning 155 Costa Rica matches in the public read check. The local job board offers optional mode, location, area and experience filters with unknown details included by default. The [batch workflow](AI_INTEGRATION.md#batch-assessments) accepts up to five reviewed jobs and serializes assessment and CV work through the existing worker. There is no database migration or new service.

Verification passed 56 backend tests, seven frontend tests, eight offline bridge tests, the TypeScript build and five read-only checks on the regular stack. Chromium 159 covered board activation, a synthetic search, a remote location label, filtering, consent, progress, score refresh, cache reuse and cancellation. A second run restarted only the test app during a three-job batch. The first result persisted, the second was cancelled and the third was never sent. No live model request or automatic application was made.

## Acceptance criteria

| Phase | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 0. Design approval | This documentation | Owner approves scope, defaults, isolation model and phased source policy; no application code yet. |
| 1. Foundation | Compose, pinned dependencies, SPA shell, FastAPI, DB, Alembic, tests | Fresh stack starts from documented command; healthy app/DB; only loopback port exposed; empty DB migrates and survives down/up; no credentials in repository or logs. |
| 2. Profile and manual jobs | Profile/editor, preferences, template versions, job import/list/detail | All profile sections persist; changing a fact creates a new revision; manual URL/text import succeeds; duplicate exact listing updates rather than creates; statuses and original links visible. |
| 3. Authorized discovery | Greenhouse pilot, source registry, progress, schedule and cancel | Test configured public board read with allowed access and synthetic fixtures; Costa Rica/remote filters work; partial provider errors retained; run can cancel; concurrent run rejected; configured daily execution occurs while up; no catch-up after downtime. Add Lever/Ashby only after independent validation. |
| 4. Codex assessment | Internal runner, provider abstraction, structured output, fit UI | Device-code or another official auth method works inside the isolated rootless Podman runner as permitted; credentials scoped; restrictive tools/FS/network verified with synthetic secret and injection tests; JSON validated; score reproducible; mandatory/desired and unknowns visible; quota/error degrades gracefully; cancellation terminates process tree. If actual sandbox/auth fails, disable AI and resolve before merging real-data feature. |
| 5. CV workflow | English/Spanish draft, LaTeX template, edit, regenerate, PDF | Two language variants compile from known facts; original template preserved; accented text and selectable PDF order checked; HTML/PDF preview and download work; edited revisions recompile; failure preserves previous good output; malicious source text cannot become executable TeX. |
| 6. Application tracking and release | Manual applications, activity log, operational cleanup | Open official link, record manual status and notes, display history; restart preserves all records/files; backup and restore verified in fresh stack; destructive reset documented and never automatic. Automatic submission remains off/unavailable. |
| 7. Source expansion | Costa Rican public portals and other permitted feeds | Per-source permission/terms and retention reviewed; original link and access strategy documented; real authorized read test, duplication and expiry tests; internal-only PIEP competitions excluded from actionable results. Manual import remains the fallback. |
| 8. Optional automatic submission | Policy UI, deterministic gate, verified authorized adapter | Explicit employer opt-in plus global switch default off; all mandatory/evidence, availability, CV, declarations and authorization gates verified; blocked cases pending review; single reservation; duplicate, crash and ambiguous receipt tests; revocation/kill switch respected before send. No real submission tests unless owner authorizes exact target and mechanism. No release if no authorized adapter exists. |
| 9. Optional providers | OpenAI or Claude Code if justified | Use the same contract and tests. Verify cost, isolation, data handling and output capability separately. No provider added merely to complete the list. |

The first usable MVP is phases 1-6. The owner can manually import public-sector vacancies even before their connectors are verified. Phase 8 is conditional, not a commitment to bypass unsupported portals.

## Testing policy

- Unit: URL normalization, canonical deduplication, profile and job revision invalidation, requirements score, scope/eligibility gate, locale and LaTeX escaping, cancellation and retry logic.
- Integration: use a real containerized PostgreSQL database, migration from empty/previous schema, mock HTTP responses, failure/rate-limit/expiry semantics, scheduler startup and missed-run behavior, fake AI, PDF compilation with bundled resources.
- End-to-end: browser builds a profile, starts/cancels a search, reviews a match, edits/previews/downloads CV and records a manual application. Restart and restore; verify only expected network bindings.
- Provider smoke: use synthetic profile/posting with explicitly enabled AI; test schema, isolation, timeouts, and child termination. Check actual supported flags and version. No personal information sent merely for a test.
- Submission: sandbox or mocked adapter first, ensure all gates fail closed and uncertain sends are not retried. Use no live application submission by default.

## Done means

A feature is complete only if it works in the Compose environment, has a focused automated test (or documented reproducible manual verification where an external dependency prevents automation), has meaningful error handling and updated documentation, and has no unresolved critical defect. Record what was actually tested and what remains unverified. Keep schema migrations and lockfiles committed; do not silently change a major design decision. Communicate implementation progress and decisions to the owner in Spanish.
