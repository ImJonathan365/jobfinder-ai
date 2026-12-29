# Database

PostgreSQL is the source of truth. Use SQLAlchemy 2.x and Alembic. Use bigint identity primary keys unless a public opaque task/artifact ID is useful; timestamps are `timestamptz` in UTC. Present local dates/times in `America/Costa_Rica`. Use text with checked status values, explicit foreign keys and indexes, and JSONB for genuinely flexible, validated snapshots rather than one table per CV section.

## Entity relationships

The diagram shows the target schema. Revision `0002_profile_jobs` builds on `0001_foundation` and adds `profile`, `profile_revisions`, `cv_templates`, `employers`, `sources`, `jobs` and `job_listings`. Revision `0003_discovery` extends sources and creates `settings`, `search_runs` and `search_source_results`. Revision `0004_evaluations` adds `evaluations`. Revision `0005_resumes` adds `resumes`. Revision `0006_applications` adds `applications` and `application_events`. Revision `0007_public_boards` extends source access and adds `sources.lever_location` and `jobs.availability_checked_at`.

The migration inserts the singleton, its empty first revision with Costa Rica preferences and the manual source. The active template starts unset until the owner supplies reviewed LaTeX. A row lock on the singleton serializes saves. Profile and template versions are append-only through the API. Removing a profile record in the editor leaves it in earlier snapshots.

Manual import serializes writes using the manual source row. The unique key is the normalized URL. Normalization lowercases the host, omits port 443 and removes UTM, gclid, fbclid and msclkid parameters. Paths, fragment routes and other query fields retain their identity. A separate unverified employer record belongs to each manual job so a similar name cannot cause an automatic merge. Reimport updates the last-seen timestamps. A change to title, employer, location, work mode or description advances the content revision. The first original URL is retained.

```mermaid
erDiagram
    PROFILE ||--o{ PROFILE_REVISIONS : versions
    PROFILE ||--o{ CV_TEMPLATES : versions
    EMPLOYERS o|--o{ SOURCES : scopes
    EMPLOYERS ||--o{ JOBS : offers
    SOURCES ||--o{ JOB_LISTINGS : provides
    JOBS ||--o{ JOB_LISTINGS : references
    SEARCH_RUNS ||--o{ SEARCH_SOURCE_RESULTS : tracks
    SOURCES ||--o{ SEARCH_SOURCE_RESULTS : reports
    PROFILE_REVISIONS ||--o{ SEARCH_RUNS : uses
    JOBS ||--o{ EVALUATIONS : assessed
    PROFILE_REVISIONS ||--o{ EVALUATIONS : supports
    JOBS ||--o{ RESUMES : targets
    PROFILE_REVISIONS ||--o{ RESUMES : supports
    CV_TEMPLATES ||--o{ RESUMES : renders
    JOBS ||--o| APPLICATIONS : tracks
    RESUMES o|--o{ APPLICATIONS : selected
    EMPLOYERS ||--o| APPLICATION_POLICIES : opts_in
    APPLICATIONS ||--o{ APPLICATION_EVENTS : records
```

## Phase 7 persistence

The source access constraint permits verified Greenhouse, Lever and Ashby boards. Lever and Ashby have a unique case-insensitive token per provider. The original token remains available for requests. The optional Lever location is part of the fixed board configuration. Search snapshots record the connector and location. Historic snapshots without a type use Greenhouse.

A listing is unique by source and native ID. For Lever and Ashby a matching canonical manual URL ending in the same posting UUID can join the job. Keep each original URL. A complete successful board refresh updates the job's availability and check timestamp following the [expiry rules](SOURCES.md). Availability changes preserve content revisions and tracking history.

## Phase 6 persistence

The job row is locked during each manual save, including creation. A changed record and its complete activity snapshot commit together. A unique job key prevents duplicate tracking. Version checks protect against concurrent edits. Repeated identical saves create no event. Status and submission use calendar dates because a user may only know the local day. The system timestamps edits independently. The owner can correct a previous status without altering older history. Earlier notes also remain in backups.

## Phase 5 persistence

Each request gets a UUID and references the job and its content revision, the immutable profile snapshot, a language, the model and prompt version, the template (null for the built-in ATS version) and an optional current evaluation. The reviewed generation input hash identifies reusable drafts. An edit retains that input provenance. Rendering stores separate SHA-256 digests for the exact PDF and UTF-8 TeX bytes.

A draft needs an explicit human check before the local renderer creates a new version with a parent reference. Each edit and regeneration appends a row. Successful rendering and owner approval are separate states. A profile or job change marks old versions stale while preserving access to prior files. The API refuses approval of stale, missing or modified output. The partial unique index limits active CV work. Startup marks abandoned work interrupted.

The private volume stores each pair at `/data/artifacts/<revision UUID in hex>/resume.{pdf,tex}`. The application derives both filenames from the ID. No client-supplied path enters storage. The [CV workflow](CV_WORKFLOW.md) describes handling and limits.

## Phase 4 persistence

One UUID identifies each assessment attempt. A partial unique index allows one active assessment across all jobs. The worker closes its transaction before contacting Codex. On restart, leftover active rows become `interrupted` with code `process_restarted`. Cancelled and failed attempts retain history with null scores and results.

Successful rows contain the validated assessment, cited excerpts, reduced evidence, local score and version metadata. Protect this table and its backups as profile data. Raw prompts, CLI logs and credentials are excluded. A SHA-256 digest binds reviewed input to the job ID, content revision, profile revision, fixed model, prompt/schema and rubric versions. The latest matching success remains current after a failed refresh. Only current successes contribute to fit sorting and filtering.

## Phase 3 persistence

The Greenhouse board token is the source configuration key. The native post ID identifies a listing within that board. Cross-source matching requires the same canonical URL and an explicit post ID in the job path or `gh_jid`. The job keeps its tracking state and original links. The list shows one row per job and details include every associated listing.

Settings persist the local daily time, enabled switch, timezone and run budget. APScheduler computes future occurrences in memory. A partial unique index permits one queued, running or cancelling search. Each run references the profile revision and snapshots the board IDs, tokens, employer names and timeout. Per-source records store counters and safe error codes. Run totals are computed from these records. The original provider response is not stored.

## Tables (logical schema)

Common audit fields `created_at` and `updated_at` are omitted below. Revisions/events are immutable except explicit retention/deletion by the owner; foreign keys are restrictive by default to preserve history.

| Table | Key fields and constraints |
| --- | --- |
| `profile` | Singleton `id=1`; `current_revision_id`, `current_template_id`. Bootstrap transaction creates first revisions and sets pointers. |
| `profile_revisions` | `id`, `profile_id` FK, `version` integer unique per profile, `data` JSONB (see below). |
| `cv_templates` | `id`, `profile_id` FK, `version` unique per profile, `name`, `latex_template` text, `reviewed_at` nullable. Owner-controlled, no external template input. |
| `settings` | Singleton `id=1`, `schedule_enabled`, `daily_time` local time, `timezone` default Costa Rica, `ai_enabled`, `ai_calls_per_run`, `run_timeout_seconds`, `auto_submit_enabled` default false. No secrets. |
| `employers` | `id`, display name, normalized name, official URL nullable; stable identity and user-editable aliases. Avoid treating names alone as unique across unrelated organizations. |
| `sources` | `id`, `employer_id` optional FK, `connector_type`, stable `config_key` unique within connector type, non-secret `config` JSONB, `enabled`, `access_status` (verified/unknown/blocked), `access_reviewed_at`, `access_notes`, `last_success_at`. Only validated configurations may be enabled. Include a built-in manual source. |
| `jobs` | `id`, `employer_id` FK, `title`, `location`, `work_mode`, `remote_eligibility`, `description_text`, optional `published_at` and `closing_at`, `official_apply_url` nullable, `availability` (open/closed/unknown), `verified_at`, `availability_reason`, `tracking_status`, `first_seen_at`, `last_seen_at`, `content_revision`, `content_hash`. Canonical job; revisions increment only on material content changes. |
| `job_listings` | `id`, `source_id` FK, `job_id` FK, `external_key` non-null (source-native ID or normalized URL), `source_url`, `canonical_url`, `source_payload` JSONB optional and limited by terms, optional `requisition_id`, source-specific availability, fetch timestamps and `last_verified_at`. Unique `(source_id, external_key)`. Preserve aliases and provenance. |
| `search_runs` | `id` UUID, `trigger` (manual/scheduled), `profile_revision_id` FK, `config_snapshot` JSONB, `status`, `phase`, `started_at`, `finished_at`, `cancel_requested_at`, `counts` JSONB, `error_code`, redacted error summary. |
| `search_source_results` | `id`, `run_id` FK, `source_id` FK, unique pair, `status`, `counts` JSONB, timestamps, `error_code` and redacted summary. |
| `evaluations` | `id` UUID, `job_id` FK, `profile_revision_id` FK, `job_content_revision`, `provider`, `model`, `prompt_version`, `rubric_version`, `input_hash`, `status`, `score` nullable (check 0-100), `result` JSONB, `error_code`, `started_at`, `finished_at`. Multiple results retained; only successful current revisions count as current. |
| `resumes` | UUID primary key, job, profile revision, optional evaluation, template and parent references, job content revision, language, model, prompt version, input hash, status, validated JSONB content, PDF and TeX digests, redacted error code, start, finish and approval timestamps. |
| `applications` | Unique `job_id` FK, manual-only `mode`, `version`, `status`, `status_on`, optional `submitted_on`, `notes`, optional `resume_id` FK and `updated_at`. |
| `application_events` | Unique (`application_id`, `version`), user actor, action (created, status_changed, edited), status, both dates, notes, CV reference and `created_at`. Append-only through the API. |
| `application_policies` (future) | `employer_id` unique FK, `enabled` default false, `minimum_score` check 0-100, `consent_version`, `confirmed_scope` JSONB (specific authorized source, CV policy, declaration text hashes/answers/evidence refs), `confirmed_at`, `revoked_at` nullable. Keep sensitive values out of logs; re-confirm changed wording or data. |

Application tables can be introduced in stages; do not design speculative integration-specific tables before authorization.

### Profile data

Profile snapshot JSONB is deliberately simple for a single user. Validate with Pydantic. Sections: contact, summary, education, experience, certifications (status/date/issuer), skills, projects (repository and evidence), languages, preferences. Every fact or record has a stable ID; store user-confirmed facts with confirmation time, and preserve IDs across revisions unless removed or replaced. Changing facts invalidates their old confirmations. Graduation or certification status must be explicit; unknown remains unknown. Don't store credentials or unnecessary identity documents.

### Assessment and CV JSON

Assessment: summary, requirements array (stable requirement ID, source excerpt, mandatory/desirable/unclear classification, met/missing/unknown status, profile fact IDs, rationale), uncertainties, counts, insufficient-evidence indicator. Backend validates references, computes score, and stores the source/profile revision used. Persist a minimal job excerpt/snapshot needed to explain the result, subject to source terms.

CV content contains ordered entries with a title, description and fact reference. The renderer derives localized section headings from the language and cited records. Renderer inserts contact fields locally. Persist the validated content and snapshot references; require a new revision after owner edits. Missing PDF/TeX artifacts are a recoverable error, not a successful preview.

## Identities, deduplication, and indexes

1. Upsert listing by unique source/native key. If no native ID, use normalized official URL as the source key (remove known tracking parameters, not identity parameters; keep original URL).
2. Match canonical job using verified employer + native requisition identifier where available or identical normalized official application URL that uniquely identifies a posting. Index normalized URLs and employer/requisition hints; confirm candidate match before merging. Do not assume generic career URLs identify a job.
3. Similar employer/title/location alone is a possible duplicate flag, not proof. Mark for manual review and allow merging; carry all listings and application history to the survivor. Never merge distinct or reposted requisitions automatically. Block automatic submission for ambiguous duplicates.
4. Refresh content hash/revision when material job data changes. Mark prior evaluation/CV stale by comparison with current profile/job revisions. Never close a job just because one fetch failed.
5. Index `jobs(employer_id, availability)`, `jobs(tracking_status, last_seen_at)`, `job_listings(job_id)`, `evaluations(job_id, profile_revision_id, job_content_revision, finished_at)`, `resumes(job_id, created_at)`, `application_events(application_id, version)`. Add a partial unique index on a constant for search run states queued/running/cancelling.
6. Reserve an application row in a transaction with its unique job constraint and row lock before any future external send. Transition to sending and append the attempt event before network I/O, commit, then update only upon a known outcome. A crash/timeout after sending is unknown, never silently retried. Do not promise exactly-once delivery across external systems; use provider idempotency if available.

## States

| Entity | Allowed values / transition notes |
| --- | --- |
| Search run | queued -> running -> succeeded / partial / failed; queued or running -> cancelling -> cancelled; abandoned active -> interrupted. Partial means some work failed, was unavailable, or hit a limit. |
| Search source result | pending, running, succeeded, partial, failed, skipped, cancelled, interrupted |
| Evaluation / resume | queued, running, cancelling, draft (CV only), succeeded, failed, cancelled, interrupted. Revision mismatch determines staleness. |
| Job tracking | new, saved, in_review, applied, interview, offer, rejected, not_interested, archived. Owner may correct manually. |
| Application | pending_review, ready, submitted, interview, offer, rejected, withdrawn, unknown, failed. User-reported only. No transmission or external receipt. |

A single successful past evaluation is never considered current if its relevant inputs or rubric changed. Source-specific status may differ from canonical availability; authoritative information wins, conflicting evidence is unknown pending review.

## Storage and migrations

Store DB rows and revisions in PostgreSQL; store generated `.tex`/`.pdf` under a dedicated mounted directory by opaque resume ID. Write to temporary files then atomically rename, persist paths only after generation succeeds, and clean orphaned temp/artifact files with a controlled retention command. Do not allow arbitrary paths or symlinks. Back up the DB and files together.

Review every Alembic migration, including partial indexes/check constraints and changes to JSON schema. Test upgrade on empty DB and on previous schema with fixtures. See [Alembic autogenerate](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) and [Deployment](DEPLOYMENT.md).
