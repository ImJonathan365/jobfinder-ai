# REST API

Foundation exposes the following read-only routes and a local [OpenAPI schema](http://127.0.0.1:8000/openapi.json). The SPA is served at `/`. Interactive API documentation is disabled to avoid external CDN requests.

| Method | Path | Response |
| --- | --- | --- |
| GET | `/health/live` | 200 with `{"status":"ok"}` while the process responds |
| GET | `/health/ready` | 200 with `{"status":"ready"}` when PostgreSQL answers and its Alembic revisions match the packaged heads. Otherwise 503 with error code `not_ready` |

Domain endpoints use `/api/v1`, JSON UTF-8 and English field names. See [Deployment](DEPLOYMENT.md) for Host, Origin and mutation checks. The usage sections cover the implemented endpoints. Other operations in the target contract below are planned.

## Local submission review

Use `/jobs/{id}/submission-review` under the same API prefix. There is no network submission route.

- GET returns the exact employer ID and name, global and employer policies, review scope, checks, blocking reasons and the 20 latest reviews. A policy starts disabled at version zero. The initial employer threshold is 85.
- PATCH accepts `target` (`global` or `employer`), `employer_id`, current policy `version`, Boolean `enabled` and integer `threshold` from 1 to 100. Only the employer threshold affects scoring. Saving a preference appends a new version. Use false to revoke. A changed employer or stale version returns 409.
- POST accepts the exact `scope` from GET and `confirmed`, an array of individually checked IDs. A changed scope returns 409. Unknown IDs and extra properties are invalid. Incomplete checks are recorded as reasons for review. The server returns the refreshed review. It creates a pending record if missing or returns a ready record to pending while retaining notes and the linked CV. It preserves previously reported outcomes. Neither a model nor an HTTP request can supply a channel, authorization, destination or receipt.

## Catalog, filters and batch assessments

Catalog entries populate the existing board registration endpoint. **Check and enable** sends a reviewed check followed by an enable request only on success. A failure can leave a verified but disabled record, which the owner can enable separately.

- `GET /jobs` accepts `work_mode` (remote, hybrid, on_site, unknown), `location`, `area` (software, cloud_devops, infrastructure, networks, security, support, data, other), `level` (entry, mid, senior, lead) and `include_unknown` (default true). Area and level are independent bilingual title hints. A title may match multiple categories. Explicit filters also include unclassified titles or missing fields unless strict matching is requested. Location uses case-insensitive substring matching and treats blank, Unknown and Remote as unspecified. These filters run before pagination and do not change records or expand discovery scope.
- The derived `remote_scope` is null for non-remote or unknown modes. For remote jobs it is `costa_rica` for explicit country matches, `worldwide` for accepted worldwide labels, otherwise `unconfirmed`. This is a location signal only.
- `GET /jobs/{id}/evaluation-input` also returns `cached`. Use the preview for every selected job. Review any data to be sent before consent.
- `POST /evaluation-batches` accepts one to five distinct jobs in order and returns 202. Each item carries a positive `job_id` and its reviewed 64-character lowercase SHA-256 `input_hash`. Set `consent` to the boolean true and `max_calls` to an integer from zero to the selection size. Invalid selections return 422 and a busy worker returns 409.
- `GET /evaluation-batches/latest` returns null after process startup or the latest batch with its UUID, status, cap, attempted count and per-job status, reason and evaluation ID. No prompts or evidence are exposed by this route. Poll during execution. Individual results remain accessible through job assessment history.
- `POST /evaluation-batches/{id}/cancel` stops the active operation and skips pending jobs. An unknown or replaced batch returns 404. The current process retains only the latest batch. See [batch limits](AI_INTEGRATION.md#batch-assessments).

## Phase 7 usage

- `POST /sources` also accepts `{"connector_type":"lever","employer":"Example","board_token":"example","lever_location":"San Jose, Costa Rica"}` or `{"connector_type":"ashby","employer":"Example","board_token":"Example"}`. Location is optional and limited to 120 characters for Lever only. Preserve token case on the new providers. Duplicate tokens within a provider return 409 even when only case differs. Choose the location carefully because the saved scope is fixed.
- Apply the same check and enable steps as phase 3. Search results include `connector_type`. Earlier snapshots default to Greenhouse. Source lists include nullable `lever_location`.
- `GET /jobs?source=lever` and `GET /jobs?source=ashby` include associated manual records. Responses include nullable `availability_checked_at`. See [source rules](SOURCES.md) for expiry and location scope.
- For a direct PIEP listing, `POST /jobs/import` requires the additional boolean `external_competition: true` after user verification. The general directory and clear internal competitions are rejected with 422. This flag is local validation input and does not become part of the posting.

## Phase 6 usage

- `GET /applications?q=...&status=...` filters by title or employer and exact status. Returns a page ordered by last edit, excluding notes. Job responses expose `application_status` independently of `tracking_status`.
- `GET /jobs/{id}/application` returns the manual record or JSON null for a known job. `GET /jobs/{id}/resumes?rendered=true` lists successful versions for linking.
- `PUT /jobs/{id}/application` accepts all six fields below. Use version zero for creation (201), then the current version for edits (200). An identical retry returns the current record without another event. Conflicting edits return 409. Reload before retrying.
- `GET /applications/{id}/events` returns a newest-first array of saved versions, including notes, CV ID, actor, action and timestamp. Both application lists and events accept `limit` (default 20, maximum 100) and `offset` (default 0).

```json
{"version":0,"status":"submitted","status_on":"2026-12-22","submitted_on":"2026-12-22","notes":"Example only","resume_id":null}
```

Use [manual states](DATABASE.md#states) and ISO calendar dates in Costa Rica. No future dates. The status date must be on or after submission. Submission date is required for `submitted`, null for `ready` and `pending_review`, otherwise optional. Notes allow up to 4,000 characters. Supply null or the UUID of a rendered CV for this job. The API rejects automatic mode. There is no submission endpoint.

## Phase 5 usage

The [CV routes](#cvs) are implemented. Start with `GET /jobs/{id}/resume-input?language=en`. Use `es` for Spanish. Omit `template_id` to use the active template or built-in fallback, use 0 for the ATS default, or supply a reviewed version ID. The response contains the minimized `data`, selected template, optional assessment and cache IDs and `input_hash`.

After review, post `{"language":"en","input_hash":"<reviewed hash>","confirmed":true}` with the same template selection. The initial POST can return a cached version with status 200. A fresh draft or regeneration returns 202. Poll the version until it leaves queued, running or cancelling. Changed input and incompatible work return 409. Rendering requires a separate review of the structured draft.

For a revision, post `{"confirmed":true,"content":{"entries":[{"fact_id":"<confirmed UUID>","title":"Python","detail":"..."}]}}`. Optionally specify a different layout with `template_id`. The default is the saved parent template. At most 80 unique entries are accepted. Check `stale`, `files_available` and `error_code` before using a version. The approval body is `{"confirmed":true}` and cancellation uses `{}`.

## Phase 4 usage

- `GET /ai/status` reports local bridge availability, for example `{"provider":"codex","model":"gpt-6-luna","enabled":false,"auth":"unchecked","reason":"bridge_disconnected"}`. A connected bridge reports `ready` and `subscription` (or `fixture` in tests). This local probe never starts the CLI, checks remote quota or affects readiness.
- `GET /jobs/{id}/evaluation-input` prepares the reduced description and confirmed facts in `data` plus a revision-bound `input_hash`. Review the content before consenting. Missing confirmed facts return 409. Oversized inputs return 422.
- `POST /jobs/{id}/evaluations` accepts `{"consent":true,"input_hash":"<64 lowercase hex characters>","refresh":false}`. Returns 202 with the queued or running record, or 200 with `cached:true` for an identical successful assessment. Use `refresh:true` for an explicit new run. Changed input or concurrent work returns 409. A disconnected bridge returns 503 for new work.
- `GET /jobs/{id}/evaluations?limit=10&offset=0` returns newest first (maximum 25). Poll `GET /evaluations/{uuid}` for status, score, evidence, errors and derived `stale`. Use `POST /evaluations/{uuid}/cancel` with `{}` to request cancellation. Only successful assessments have a score and result.
- `GET /jobs` supports `sort=score` (highest first, unassessed last) and `min_score=0..100` (requires a current score). Job details also include the current `score` or null.

## Phase 3 usage

- `GET /sources` lists registered employer boards, access state, cooldown and last read diagnostics. The latest started search supplies `last_search_at`, `last_search_status`, raw `found` and accepted `matched` counts. Counts are null until a successful or partial result. `POST /sources` accepts `{"connector_type":"greenhouse","employer":"Example","board_token":"example"}` and registers a disabled source without network access. Greenhouse tokens use lowercase letters, numbers, underscores and hyphens, starting with a letter or digit. Maximum length is 80.
- `POST /sources/{id}/check` requires `{"reviewed":true}` after confirming the terms. A successful public read marks the board verified. `PATCH /sources/{id}` with `{"enabled":true}` then opts the board in. Set false to disable it. Checking is separate from enabling. Access failures can block a board. Respect the reported retry time.
- `GET /settings` returns the schedule and next occurrence. `PATCH /settings` accepts `schedule_enabled`, `daily_time` in 24-hour HH:MM format, and `run_timeout_seconds` between 30 and 3600. The timezone is fixed to America/Costa_Rica.
- `POST /search-runs` with `{}` returns 202 and the run. An active run or missing enabled source returns 409. `GET /search-runs` lists recent runs. `GET /search-runs/{id}` returns the run and per-board results. Poll every two seconds while queued, running or cancelling. `POST /search-runs/{id}/cancel` with `{}` returns 202. Repeated cancellation leaves terminal results intact.
- Counts cover discovered, new, updated, unchanged, filtered and failed items. A failed board counts as one failure when no individual posting could be processed. History and source lists support limit and offset.
- `GET /jobs` also accepts `source=manual` or `source=greenhouse`. Details include `listings` with each original URL. Greenhouse availability stays unknown.

## Phase 2 usage

- `GET /profile` returns `{version, data}`. Send the complete snapshot back with `PUT /profile` and optionally include `confirm_ids` as an array of record IDs. Preserve IDs for existing facts. New records may omit the ID to receive a UUID. Confirmation timestamps are server-issued. A changed fact requires fresh confirmation. A stale version returns 409. An unchanged submission keeps its version.
- `GET /profile/templates` lists version summaries and `active_id`. Read the source with `GET /profile/templates/{id}`. For `POST /profile/templates`, supply `name`, `latex_template`, `reviewed: true` and optional `activate: true`. Use `PATCH /profile/templates/{id}/activate` with an empty JSON object to select a saved version.
- `POST /jobs/import` requires `title`, `employer`, `source_url` and `description_text`. Optional fields are `location` and `work_mode` (unknown, on_site, hybrid, remote). Use a direct HTTPS URL with a public domain name. The server does no DNS resolution or HTTP fetching. First import returns 201. A repeated normalized URL returns 200 with the original link and tracking status preserved. Descriptions and templates accept up to 100,000 characters each.
- `GET /jobs` supports `q`, `employer`, `location`, `availability`, `tracking_status`, `sort` (newest or oldest by last import), `limit` and `offset`. Listings initially have unknown availability. `GET /jobs/{id}` adds the description and content revision. `PATCH /jobs/{id}` accepts only `tracking_status` using the [documented states](DATABASE.md#states). It updates local tracking only.

## Profile and settings

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/profile` | Current profile and version |
| PUT | `/profile` | Validate full profile; create immutable revision, require current version |
| GET | `/profile/templates` | Template versions and active template |
| POST | `/profile/templates` | Save owner-reviewed template revision; optionally make current |
| GET | `/profile/templates/{id}` | Read a template |
| PATCH | `/profile/templates/{id}/activate` | Select a reviewed revision |
| GET | `/settings` | Schedule, AI, limits, global auto-submit flag; no secrets |
| PATCH | `/settings` | Update validated settings and reschedule future cron |
| GET | `/ai/status` | Provider, configuration/auth state, recent redacted errors |
| POST | `/ai/check` | Explicit small connectivity/structured-output check, consumes usage |

## Sources and employers

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/sources` | Connectors/configurations, access state, capabilities, last result |
| POST | `/sources` | Create configuration for a supported connector |
| PATCH | `/sources/{id}` | Edit config or enable/disable; enabling requires verified allowed access |
| POST | `/sources/{id}/check` | Check permitted access and configuration without enabling automatically |
| GET / POST | `/employers` | List or create employer registry entries |
| PATCH | `/employers/{id}` | Edit employer metadata/aliases |

Prefer disabling historical sources to deleting them. A check must not bypass platform restrictions or imply that terms/authorization were verified solely by a successful request.

## Search and vacancies

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/search-runs` | Start manual search, 202 with run ID; 409 if active |
| GET | `/search-runs` | Paginated recent run history |
| GET | `/search-runs/{id}` | Status, phase, counts, per-source diagnostics, timestamps |
| POST | `/search-runs/{id}/cancel` | 202 cancellation requested; repeated request safe, terminal state unchanged |
| GET | `/jobs` | Paginated results; filters for employer, text, location, score, availability, tracking state, source; sort score/date |
| POST | `/jobs/import` | Import user-pasted real job description and original URL; validate/deduplicate |
| GET | `/jobs/{id}` | Details, provenance, latest assessment, availability and applications |
| PATCH | `/jobs/{id}` | Change local tracking status; not a remote action |
| POST | `/jobs/{id}/verify` | Check current source availability where permitted |
| POST | `/jobs/{id}/merge` | Owner-confirmed merge of duplicate canonical jobs; refuse conflicting submission records |
| GET | `/jobs/{id}/evaluation-input` | Review reduced input and its version hash |
| POST | `/jobs/{id}/evaluations` | Start or refresh an assessment (202), or reuse a matching success (200) |
| GET | `/jobs/{id}/evaluations` | Evaluation history |
| GET | `/evaluations/{id}` | Status, score, requirement evidence, uncertainties; score null until success |
| POST | `/evaluations/{id}/cancel` | Request cooperative cancellation of a standalone evaluation |

Example run response:

```json
{
  "id": "f02f29a2-1bb4-42ce-918e-7352cf80267d",
  "trigger": "manual",
  "status": "running",
  "phase": "evaluating",
  "counts": {
    "sources_total": 2,
    "sources_finished": 2,
    "discovered": 34,
    "new": 12,
    "updated": 5,
    "evaluated": 6,
    "failed": 1
  },
  "cancel_requested": false,
  "source_results": [
    {"source_id": 1, "status": "succeeded"},
    {"source_id": 2, "status": "partial"}
  ]
}
```

The example is illustrative, not a real discovery. Counts are cumulative; sources may not expose a total vacancy count. Poll the specific run while active and stop at a terminal state. Source failures or quota exhaustion are reported explicitly.

## CVs

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/resume-template` | Built-in ATS LaTeX source |
| GET | `/jobs/{id}/resume-input` | Review the reduced input for a requested language and template |
| POST | `/jobs/{id}/resumes` | Request a new draft (202) or reuse a matching version (200) |
| GET | `/jobs/{id}/resumes` | Resume history |
| GET | `/resumes/{id}` | Content, revision references, state, warnings and artifact availability |
| POST | `/resumes/{id}/revisions` | Save edited structured content and render as a new revision; 202 |
| POST | `/resumes/{id}/regenerate` | Request a fresh draft with current profile and job, same language, selected layout (202) |
| POST | `/resumes/{id}/cancel` | Cancel pending/running generation |
| POST | `/resumes/{id}/approve` | Owner records approval of a current successful revision locally |
| GET | `/resumes/{id}/pdf` | Inline PDF for browser preview; optional `?download=true` attachment |
| GET | `/resumes/{id}/tex` | Download compiled revision's LaTeX source |

PDF responses use `application/pdf` and safe `Content-Disposition`; TeX downloads use a safe filename. No artifact route accepts a filesystem path. Missing/failed artifact returns 404 or 409, not an empty PDF. Browser preview uses native PDF display and offers download fallback. The editor modifies structured content; template edits are separate and deliberate.

## Applications

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/applications` | List application status/history summary |
| GET | `/jobs/{id}/application` | Manual record or null |
| PUT | `/jobs/{id}/application` | Create/update manual tracking or pending review, notes, selected resume; never remotely submits |
| GET | `/applications/{id}/events` | Append-only action and outcome history |
| GET / PATCH / POST | `/jobs/{id}/submission-review` | Inspect, configure or save a local review |
| POST | `/applications/{id}/submit` | Future, only for a verified authorized adapter; reserve and run submission gate, otherwise 409; no AI-driven submission |
| POST | `/applications/{id}/reconcile` | Future: owner records verified remote outcome for uncertain attempt |

MVP contains manual tracking and original application links. Future automated processing calls the same application domain gate, with no privileged shortcut. An accepted request is not proof of remote submission; status/events are authoritative.

## Shared behavior

- Successful reads/updates: 200; create: 201; asynchronous operation accepted: 202. Non-search evaluation and CV generation use the same bounded background manager, persisted record status, and polling; return 409 if the operation is incompatible with active work.
- Lists: `limit` default 25 and max 100, `offset` default 0, stable sort plus ID tie-breaker, `{items, total, limit, offset}`.
- Errors: 400 for invalid domain choices, 404 unknown resource, 409 active run/version conflict/unsupported or not-ready operation, 422 schema validation, 503 temporarily unavailable dependency. Redact raw provider error details. Error envelope: `{"error":{"code":"...","message":"...","details":{}}}` (normalize FastAPI validation errors).
- Health: `GET /health/live` (process), `GET /health/ready` (DB and schema ready, no external AI call). AI provider/source availability is reported separately; outage does not make the app unusable.
- Use JSON content types and strict DTO validation; state-changing routes never use GET. Host/Origin and request-header checks on mutations, including POST imports. API does not expose credentials, external arbitrary URL fetch, arbitrary shell or raw model output.
