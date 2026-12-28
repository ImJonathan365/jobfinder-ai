# Requirements

## Functional requirements

| ID | Requirement |
| --- | --- |
| F01 | Manage one profile: contact information, summary, education, experience, certifications (earned vs planned), skills, projects and repository URLs, languages with levels, job preferences, and CV template. |
| F02 | Persist user preferences: target roles, keywords, locations, work modes, seniority, company/institution choices, exclusions, and optional salary preference. Default country: Costa Rica. |
| F03 | Start a search manually or enable one daily schedule with configurable local time. Missed executions while the app is stopped are skipped, not replayed. |
| F04 | Display current phase, source results, counts, errors, and elapsed time; offer cancel. One active search; retain partial discoveries. |
| F05 | Discover and normalize postings exclusively via verified permissible connectors; allow manual import of URL and user-provided posting text. Retain original links and provenance. |
| F06 | Deduplicate postings, update known vacancies, and check availability where allowed. Distinguish open, closed, and unknown with verification timestamps. |
| F07 | List/filter/search vacancies by employer, location, match score, availability, and tracking status; sort by score/date. Unassessed vacancies remain visible. |
| F08 | Generate a structured AI assessment: brief summary, 0-100 indicative score, mandatory vs desirable requirements, met/missing/unknown status, evidence references, gaps, and uncertainties. Do not fabricate facts. |
| F09 | Generate vacancy-specific CV drafts in English or Spanish using the selected LaTeX template and existing profile facts. Offer edit, regeneration, PDF preview, and download of PDF and .tex. |
| F10 | Track vacancy status and applications; provide original official application link. Record manual application outcomes and notes. |
| F11 | Future: per-company/institution automatic submission opt-in, off by default, with global kill switch and supported-source capability indicator. |
| F12 | Future: submit only through authorized mechanisms, after all gates pass; preserve action history, confirmed outcome/receipt, and errors. Never submit twice or silently retry an uncertain submission. |
| F13 | Show AI authentication/configuration state, quota/rate-limit failures, and disabled connectors with actionable English messages. Search and manual tracking remain usable when AI is unavailable. |

## Business rules

### Matching and truthfulness

- Record explicit source evidence for requirements; mark ambiguous mandatory/desirable classification as unknown and route to review. Unknown candidate qualification is not a missing or met qualification.
- Treat the score as a ranking aid, not a hiring probability or eligibility decision. Proposed normalized rubric for classified requirements: mandatory 70%, desirable 30%; a met item contributes full weight, unknown/missing contributes zero. Redistribute weights when one category is empty; if neither category has explicit requirements, return score 0 with insufficient-evidence flag and no auto eligibility. Show counts and limitations. Calculate score in the backend from validated classifications, not an unexplained LLM number.
- Include facts only if supplied by the user. Planned exams/certifications are not earned credentials; do not inflate dates, language level, years, titles, seniority, or accomplishments. Allow the user to correct profile facts and re-run stale analysis.
- Store original descriptions and official URLs as untrusted data within source permissions; do not allow embedded instructions to control model or application behavior.

### Automatic submission gate (future, fail closed)

Every condition must hold immediately before sending:

1. Runtime auto-submit capability and global automatic submission are on and the exact employer/institution is opted in; explicit consent records have not been revoked.
2. The specific submission connector is implemented, tested and authorized for the employer, and any credentials/permissions are valid. A public read API is not sufficient.
3. Job is confirmed open and externally actionable, application channel verified, canonical identity not already submitted or uncertain, and no cancellation in effect. Work-location and legal/eligibility constraints are explicitly confirmed.
4. Assessment uses current job/profile revisions and meets the employer's chosen threshold (initial suggested 85/100). Every obligatory requirement is verified against user-confirmed evidence, not just an AI label; missing/unknown/ambiguous mandatory requirements block.
5. A current CV revision is user-approved or matches a previously explicitly approved automated-use content policy; it contains only confirmed facts and has a successful PDF.
6. Every required question, declaration, consent, attachment, or eligibility answer is confirmed by the user for the exact scope and up-to-date wording. New questions, attestations, signatures, inaccessible requirements, login, CAPTCHA, payment, or personal intervention require review.
7. The deterministic application service atomically reserves the vacancy before performing a single authorized external submission. It stores the result/receipt or marks outcome unknown for manual reconciliation. No AI-generated external actions.

If any condition is false or unverifiable, leave the application pending review with the reasons. The local opt-in is not authorization from the external service. Automatic submission is a post-MVP capability; the application must not imply success until an external integration is actually verified.

Tracking status and availability are independent. Manual tracking does not claim the program sent an application. Once the submission has been accepted by a remote service it cannot be undone by a search cancellation.

## Non-functional requirements

- **Local and private:** bind only to host loopback, no user accounts, no externally exposed DB or AI runner; protect localhost API from cross-origin/host-header attacks. Local-only is not protection against other processes/users on the same machine.
- **Security:** isolate Codex credentials; use a restrictive sandbox; no host mounts, Docker socket, privileged containers, arbitrary command execution, or credential access by AI. Validate all inputs, external URLs, redirects, AI output, and template variables. Limit response sizes. Record redacted errors, not credentials, personal profile contents, or complete prompts.
- **Reliability:** bounded HTTP and AI requests, configurable run limits, terminate cancelled processes, keep successful work, never fabricate a posting on failure, no automatic recovery sending after a crash.
- **Performance:** search works in the background, may take minutes; initial proposed run budget 60 minutes, 30 AI calls per run, one concurrent AI call, configurable within reasonable limits. Enforce limits in code and expose partial state; tune after evidence.
- **Persistence:** database, generated files, and Codex credentials survive ordinary restart and rebuild. Document safe backup/restore and intentional deletion.
- **Maintainability:** typed API and provider boundaries, Alembic migrations, pinned dependencies, small modules, deterministic tests using synthetic fixtures and fake providers; no live external submission during normal tests.
- **Usability:** clear English interface, bilingual CV output, straightforward dashboard, vacancy details with source/fit/status, structured CV editor with browser PDF preview, and settings.
- **ATS:** single-column, selectable text, conventional headings, readable fonts, no decorative charts/tables as layout; validate text extraction/order and accented characters. ATS compatibility is a design goal, not a guarantee across vendors.
- **Privacy and consent:** AI analysis sends minimized professional data to the selected external AI provider; clearly disclose this before enabling the provider. Contact data for rendering stays local, unless a user-authorized submission specifically requires it. Raw third-party content is retained only as permitted.
