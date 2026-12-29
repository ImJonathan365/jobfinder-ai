# MVP verification

Phase 6 release check on 2026-12-29. The normal Compose application upgraded from `0005_resumes` to `0006_applications`. Both services reported healthy. Only 127.0.0.1:8000 was published on the regular stack. The SPA, liveness, readiness and AI status endpoints returned 200 with the AI bridge disconnected.

## Automated checks

Run the [offline bridge suite](AI_INTEGRATION.md#offline-bridge) after building the isolated runner. Use the dedicated Compose test project and its fixture database. Never use the normal database for write tests.

| Check | Result |
| --- | --- |
| React build stage | 6 tests passed, TypeScript and Vite build succeeded |
| Compose with PostgreSQL | 46 tests passed, including simultaneous saves, idempotent retries, dates, filters, note history and rejection of automatic mode |
| Rootless Podman and Compose | 7 offline integration tests passed in 108.456 seconds, including ten simulated postings, cancellation, quota and credential failures, assessment reuse and bilingual CV versions |
| Normal stack | 5 read-only foundation checks passed again after upgrade |

The CV flow accepts a rendered revision for the same vacancy and rejects drafts and other jobs' files. An attempted POST to a submission path left the manual history unchanged. No submission adapter exists. All model responses in this phase were simulated. See [quota review](AI_INTEGRATION.md#mvp-quota-review) for prior subscription measurements.

## Browser walkthrough

Chromium 159 ran headless with a temporary profile and its native PDF viewer. The test used the compiled SPA, PostgreSQL, Tectonic and the offline Podman bridge. A temporary Compose override replaced both test tmpfs data mounts with new project-specific named volumes and published the test app on 127.0.0.1:18006. A browser resolver rule mapped localhost:8000 to that port and blocked external names. Verify the fixture API is present before entering test data. Never enable these fixtures on the regular stack.

1. Save and confirm a fictional contact and Python skill. Add the fixture board token `mvpfixture` in **Discover**. Check and enable the synthetic board. Run a search. Two of five sample postings passed the location filters.
2. Open the local backend developer listing. Review and assess the fictional facts using the offline bridge. Check the 70/100 fixture score and SQL gap. This score tests presentation and data flow only.
3. Draft a Spanish CV using the saved assessment. Edit and verify the wording. Render, inspect the one-page PDF, download PDF and TeX, and approve the saved version.
4. Open **Track application**. Save a submission date, CV and note. Change the status to interview with a later date and revised note. Check both events, filter the list and reopen the record. The original fictional URL opened in a separate tab with external resolution blocked. No employer was contacted.
5. Review desktop and 390-pixel layouts. The tracker fit the narrow viewport without horizontal page overflow. Switching temporarily to a pre-submission status hid the date input and switching back before saving preserved the original date.
6. Enable a second board using `slowfixture`. Start and cancel a search. Check **Cancelled** and reopen the previous result. The saved assessment, PDF and history remained available with the bridge disconnected.

Other browsers, physical mobile devices and commercial ATS products were outside this check.

## Recovery drill

- Stopping the fixture stack ended the attached offline runner. Startup retained the database, approved CV and both application events. The live launcher rejected the fixture stack before starting an account session.
- Ran [backup and restore](DEPLOYMENT.md#postgresql-and-artifact-backups) with synthetic data. Both archive checksums passed. A second project started with an empty PostgreSQL database and fresh artifact volume. Restored both archives before starting the application.
- Verified the profile, search result, assessment, approved CV and both dated events including notes. Reopened the PDF and tracker in Chromium. The browser downloads, restarted service and restored service produced matching SHA-256 digests.

| Synthetic artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| PDF | 9,913 | `31c8af4d710262977256d3bb41edcc5e79298f26d3314be7ab85f1ddde12e750` |
| TeX | 470 | `163f8122541ce33688f92cd506e21c734ccf32361719e837cf67fbb29edfcbec` |

Compose removed the test containers and networks. The destructive reset was checked only in dry-run mode on the lab project. Named volumes were retained. No host cleanup, account reset or real-data restoration was performed.
