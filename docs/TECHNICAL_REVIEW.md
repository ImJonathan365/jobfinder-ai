# Technical review · 2026-12-29

The local release supports search, review, consented Codex assessments, bilingual CVs, manual tracking and submission review. The phase 8 external release condition remains unmet. [No supported board grants applicant-side submission access](ARCHITECTURE.md#cv-and-application-workflow). No real application was sent. No live model request or paid fallback was used in this review.

## Verification

| Check | Observed result |
| --- | --- |
| Docker Compose, fresh test DB | 65 backend tests passed at `0008_submission_review`. Seven frontend tests, TypeScript and Vite passed. |
| Local application | Private backup before upgrade from 0007. Five read-only checks passed. Both services healthy. No opt-ins or simulated activity in the regular submission tables. |
| Sources and review | Chromium 159 exercised the catalog, 11 manual portal links, access review and activation, search, employer consent and revocation, pending status and history. The synthetic board returned two records and one public match. Desktop and 375 px layouts were checked. External links were inspected without submitting a form. |
| Submission gate | In-process fixtures exercised mandatory evidence, score, stale inputs, policy changes, failed CV integrity, intervention, changed wording, cancellation, concurrent reservations, interruption, timeout and mismatched receipts. Only the test adapter returned an accepted receipt. The adapter performs no network I/O. A real integration would require a separately reviewed dispatch boundary with no open database transaction over network I/O. |
| Offline Codex bridge | Eight tests passed, including ten synthetic postings, cancellation, interruption, bilingual PDF generation, versioning, downloads and batches. This tests transport and validation. The earlier [live accuracy trial](CODEX_PILOT.md) was not repeated. |
| Isolation | Three namespace tests, two process tests and seven inference tests passed. The account fixture rejected seven unsafe states, API keys, five forbidden destinations and a TLS name mismatch. Eight sensitive controls were denied inside the sandbox. TLS was verified to the two allowed services without logging in. |
| Docker recovery | Recreated services and restored a checked backup into a fresh project. Counts matched for nine jobs, two applications, three activity events, nine evaluations, eight CV revisions, one local review and two employer policy changes. Four PDF and TeX files retained owner-only permissions and matching content digests. |
| Podman runtime | The [isolated trial](DEPLOYMENT.md#rootless-podman-compatibility-and-rollback) passed startup, networking, health, persistence, restore, PDF and offline bridge checks with prebuilt images. The Compose build started a privileged helper which was stopped and removed. Keep the current split. |

Reproduce the [Compose tests](DEPLOYMENT.md#isolated-integration-tests), [offline bridge](AI_INTEGRATION.md#offline-bridge) and [recovery drill](DEPLOYMENT.md#restore-to-a-fresh-project) with synthetic records. Use `sh scripts/probe-podman.sh` and `sh scripts/codex-account.sh verify` with the pinned local probe. The latter uses a separate fixture store and checks TLS. Keep real authentication out of test projects.

## Security and maintenance

- Inspect tracked paths and all local Git refs. Run [Gitleaks](https://github.com/gitleaks/gitleaks) v8.30.1 offline with read-only mounts on Git metadata and an export from `git archive HEAD`. Use `gitleaks git --log-opts="--all --full-history" --redact=100` and `gitleaks dir --redact=100` on the export. Confirm the commit count to detect incomplete scans. No credential finding in either scan. The existing tracked `.codex/config.toml` contains project tool preferences only. Runtime auth, profiles, CV artifacts, logs, database archives and private environment files remain outside Git. No history rewrite.
- Both build contexts use allowlists. Local environment, database passwords and the Podman authentication file were mode 0600. Secret and backup directories were 0700 and backup files 0600. The application uses a read-only root, dropped capabilities and no-new-privileges. Only the application publishes a host port at `127.0.0.1:8000`. The log pattern check found no token or email matches. Keep logs and backups private. Scans cannot prove absence of every sensitive string.
- [OSV](https://osv.dev/) returned zero matches for 25 locked Python packages, 82 frontend entries and seven CLI entries. The two npm lockfile audits reported zero vulnerabilities. The checks sent public package names and versions only.
- The [Debian review](DEBIAN_ADVISORIES.md) lists installed versions, affected services, urgency and maintenance steps. Standalone native binaries and the entire TeX bundle were not independently assessed for every advisory.
- Keep private backups and authentication out of Git. If a secret is exposed, stop publication, revoke or rotate it, check access and request approval before any Git history repair.

## Approved cleanup and final check

The owner authorized deletion of temporary test volumes only. The six test databases were checked from copies in memory with the originals mounted read-only. Profile fields, notes, source URLs and artifact digests matched the test cases. Four retained backup sets passed checksum verification. No project data or backup directory was removed from the main installation.

Removed eight Docker volumes for the phase 6 and phase 8 test and restore pairs. Removed four rootless Podman database and CV volumes, the disposable Codex fixture volume and the BuildKit cache identified by creation time and matching project file hashes. The real account and shared channel volumes remain. The launcher can recreate the synthetic fixture store. No global cleanup was used.

The final inventory found no privileged Docker containers, no Podman containers or pods and only the default Podman network. The application and database were healthy at the current migration. The UI returned HTTP 200 on loopback. All 65 isolated backend tests and five read-only installation checks passed again with the live bridge disconnected.
