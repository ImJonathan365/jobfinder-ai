# Costa Rica source review

Reviewed on 2026-12-29 for personal discovery. Each connector reads public listings for a selected employer. There is no national index, arbitrary URL fetcher, authenticated portal session or submission operation. No board is enabled by default. Search sends no profile data and starts no model operation.

## Directory

**Sources** uses the existing employer catalog and registered boards. The latest started search per board supplies its local time, outcome and both the raw count read and the total of new, updated and unchanged matches. A failed or unfinished read has no reliable count. An access check can update the last successful read without starting a search. Manual links never trigger a server request to the portal or imply permission to collect data.

## Employer catalog

On 2026-12-29 the public connectors returned 155 listings with a Costa Rica location across 34 distinct publisher boards. The count excludes worldwide-only matches and unlisted posts. It is a point-in-time count by publisher, not a count of unique employers hiring directly or a guarantee of ongoing vacancies. The sample favors software, infrastructure, security, data and support teams. Some publishers also recruit for other roles.

| Employer and official board | Provider | Costa Rica listings |
| --- | --- | ---: |
| [3Y Health](https://jobs.ashbyhq.com/3y-health) | Ashby | 7 |
| [ActiveCampaign](https://jobs.lever.co/activecampaign) | Lever | 1 |
| [airSlate](https://jobs.lever.co/airslate) | Lever | 2 |
| [Aleph](https://jobs.lever.co/aleph) | Lever | 3 |
| [Backblaze](https://job-boards.greenhouse.io/backblaze) | Greenhouse | 11 |
| [Bluelight Consulting](https://jobs.lever.co/bluelightconsulting) | Lever | 10 |
| [Capchase](https://jobs.ashbyhq.com/capchase) | Ashby | 1 |
| [Clara](https://job-boards.greenhouse.io/clara) | Greenhouse | 1 |
| [Cloudbeds](https://job-boards.greenhouse.io/cloudbeds) | Greenhouse | 2 |
| [Coforge](https://job-boards.greenhouse.io/encora10) | Greenhouse | 53 |
| [Datacor](https://job-boards.greenhouse.io/datacor) | Greenhouse | 1 |
| [EBANX](https://job-boards.greenhouse.io/ebanx) | Greenhouse | 1 |
| [Empirical](https://jobs.ashbyhq.com/empirical) | Ashby | 1 |
| [JBS Dev](https://jobs.ashbyhq.com/jbs-dev) | Ashby | 1 |
| [Komodo Health](https://job-boards.greenhouse.io/komodohealth) | Greenhouse | 1 |
| [Latin Top Jobs Group](https://jobs.lever.co/ltjgroup) | Lever | 7 |
| [Livefront](https://job-boards.greenhouse.io/livefront) | Greenhouse | 1 |
| [Manifest OS](https://jobs.ashbyhq.com/manifest-os) | Ashby | 1 |
| [Meridial](https://job-boards.eu.greenhouse.io/agency) | Greenhouse | 6 |
| [Mimica](https://jobs.ashbyhq.com/mimica) | Ashby | 3 |
| [NTT DATA](https://job-boards.greenhouse.io/nttdatausa) | Greenhouse | 2 |
| [OfficeSpace Software](https://job-boards.greenhouse.io/officespacesoftware) | Greenhouse | 4 |
| [Owner.com](https://jobs.ashbyhq.com/owner) | Ashby | 5 |
| [Penumbra](https://jobs.lever.co/penumbrainc) | Lever | 9 |
| [Pragmatike](https://jobs.ashbyhq.com/pragmatike) | Ashby | 3 |
| [ROLLER](https://job-boards.greenhouse.io/roller) | Greenhouse | 1 |
| [SimSpace](https://jobs.ashbyhq.com/simspace-corporation) | Ashby | 2 |
| [Sterlington, PLLC](https://job-boards.greenhouse.io/sterlingtonpllc) | Greenhouse | 1 |
| [Sumo Logic](https://job-boards.greenhouse.io/sumologic) | Greenhouse | 4 |
| [Tebra](https://job-boards.greenhouse.io/tebra) | Greenhouse | 4 |
| [Tweag by Modus Create](https://job-boards.greenhouse.io/tweag) | Greenhouse | 1 |
| [Veeam Software](https://job-boards.eu.greenhouse.io/veeamsoftware) | Greenhouse | 3 |
| [Worldly](https://jobs.ashbyhq.com/worldly) | Ashby | 1 |
| [Zscaler](https://job-boards.greenhouse.io/zscaler) | Greenhouse | 1 |

The [catalog](../frontend/src/catalog.ts) uses direct provider URLs and the token from each URL, including the current Coforge board under `encora10`. The public API and its posting links supplied the board identities. The Lever directory pages were unavailable to the research browser, so the check used public API results and indexed official Lever postings. Bluelight is limited to its exact San Jose location. Every catalog board returned at least one normalized listing explicitly naming Costa Rica or identifying it in structured location fields. Region-only matches, mentions in boilerplate and inaccessible or oversized boards were insufficient. No real postings were imported during this check.

For local employers, [Edify](https://edify.cr/es/carrera-profesional/vacantes/), [Akurey](https://www.akurey.com/careers/) and [FusionHit](https://fusionhit.com/careers/) are manual links under **Sources → Manual sources**. No compatible verified board was established. The catalog identifies hiring location, not corporate nationality. Employer terms still require review before registration is enabled.

## Original phase 7 public reads

| Employer board | Source and token | Scope | Returned | Matched |
| --- | --- | --- | ---: | ---: |
| [Bluelight Consulting](https://jobs.lever.co/bluelightconsulting?location=San+Jose%2C+Costa+Rica) | Lever `bluelightconsulting` | Exact label `San Jose, Costa Rica` | 10 | 10 |
| [Latin Top Jobs Group](https://jobs.lever.co/ltjgroup) | Lever `ltjgroup` | Entire board | 62 | 7 |
| [JBS Dev](https://jobs.ashbyhq.com/jbs-dev) | Ashby `jbs-dev` | Listed roles | 2 | 1 |
| [SimSpace](https://jobs.ashbyhq.com/simspace-corporation) | Ashby `simspace-corporation` | Listed roles | 24 | 2 |

These are observations at test time. These four boards are also in the expanded catalog. The catalog does not activate a board automatically. Review the employer's own site and terms before enabling. A staffing firm's board identifies the publisher and may omit the end client. Check the original role and eligibility before applying.

A separate check confirmed both Lever examples return exactly one row when the registration check requests a single result. The live test ran the adapters in Compose, normalized each response and compared the resulting URL byte for byte with the source posting field. Each of the 20 matches was written twice to a temporary PostgreSQL transaction. All replays returned the same ID with unchanged content. All transactions rolled back. No job text was committed to Git, sent to Codex or added to the personal workspace. This was a replay of the same responses. Live postings can change between searches.

## Access, retention and limits

- [Lever Postings API](https://github.com/lever/postings-api) documents third-party visibility of published jobs. Use global `GET https://api.lever.co/v0/postings/{site}` in JSON mode. The optional location is a single exact published label. The Bluelight response exceeded the byte budget without this filter. Use the supplied example for that board. Up to five pages of 100 are requested sequentially with skip and limit. A full fifth page or overlapping pages produce an incomplete-read error. The global connector does not cover EU sites. Retain the public `hostedUrl`, description, plain-text requirements and closing section. The application form URL is ignored.
- [Ashby public posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) documents an employer board feed at `GET https://api.ashbyhq.com/posting-api/job-board/{name}`. Require `isListed: true`, preserve `jobUrl` and use the plain description. Unlisted records are skipped. The employer-oriented documentation and [customer terms](https://www.ashbyhq.com/resources/terms) do not establish blanket rights to retain or republish every employer's materials. No access to the authenticated recruiting API is needed.
- [Greenhouse](https://docs.greenhouse.io/job-board.html) retains the previously verified public GET flow. Its original discovery rules and unknown availability remain unchanged.
- All three require explicit board-by-board confirmation of permitted automated reads and local storage, followed by a successful check and enablement. A successful HTTP response only checks technical access. Use a source only if its terms allow keeping the required records for your intended duration. Job descriptions, historical references, derived records and backups can persist locally without a time limit. Disabling a board stops future searches and keeps existing data. There is no automatic purge or distribution feature. Skip restricted sources or those requiring an unsupported deletion deadline. Separately check whether remote assessment is allowed before sharing any posting text with Codex.
- Only known HTTPS API hosts are contacted. The transport checks public DNS addresses, pins the connection, verifies TLS, rejects redirects and unexpected media types, and limits a board read to 8 MiB across pages. Socket timeout is six seconds with a twelve-second elapsed budget checked between reads and pages. No automatic retry. A 429 response respects Retry-After or the existing fallback. Stop if access changes, a challenge appears or permission is withdrawn.
- Filter for Costa Rica country fields, explicit location labels or clearly worldwide remote work. Check secondary locations. Region-only and generic remote labels remain insufficient. A match does not establish work authorization. Provider and board together identify the source. The native ID identifies the posting. Identical post-specific canonical links can associate a manual import with a board while keeping both source links. Similar text alone never merges jobs.
- Lever and Ashby availability reflects the most recent complete successful board check, with a timestamp. A matching published record is open. Absence from a complete unfiltered board is treated as closed on that board. A filtered absence, a changed location outside scope or a now unlisted record is unknown. New appearances can reopen a job. Failed, malformed, partial and cancelled board reads provide no closure evidence. Existing records, notes and CVs survive. Always verify the destination before applying.

## Sources without an enabled connector

| Source | Official access reviewed | Decision and retention |
| --- | --- | --- |
| [Indeed](https://www.indeed.com/legal?hl=en) | Automation is restricted. The [partner agreement](https://docs.indeed.com/legal-terms/developer-agreement) provides purpose-specific access. | No applicable authorization for automated collection and storage was established. Use the employer's permitted original listing. |
| [Computrabajo Costa Rica](https://cr.computrabajo.com/avisolegal/) | The legal notice returned a robot verification challenge. | Stopped there. No API or storage permission verified. Use the portal directly. |
| [ANE](https://www.ane.cr/) and [Brete](https://www.brete.cr/) | The official portal describes the transition from ANE to Brete. | One portal family. No documented public feed with reuse terms verified. Review listings manually in the portal. |
| [Servicio Civil](https://www.dgsc.go.cr/ingreso.html) | Official entry point for competitions and recruitment information. | No documented public vacancy API with retention terms verified. Use the official competition notice and dates. |
| [PIEP](https://piep.dgsc.go.cr/PuestosVacantes) | Transparency listings mix external and internal competitions, direct promotions and substitutions. | No automated access. Require a direct listing and explicit user confirmation of external eligibility on manual import. Reject obvious internal notices. Text checks cannot independently verify eligibility. Skip unclear cases. |
| [Google Jobs](https://developers.google.com/search/docs/appearance/structured-data/job-posting) | JobPosting markup and the [Indexing API](https://developers.google.com/search/apis/indexing-api/v3/using-api) serve publishers. [Cloud Talent Solution](https://docs.cloud.google.com/talent-solution/job-search/docs/jobs) searches records supplied to its own index. | No authorized general Google Jobs feed verified. No result-page scraping, intermediary or paid service. |
| [UCR external competitions](https://rh.ucr.ac.cr/concursos-externos/) and [Grupo ICE](https://empleos.grupoice.com/content/Preguntas-Frecuentes/?locale=es_ES) | Institution-specific notices and applicant portals. | Direct links in Sources. No documented public read and retention mechanism verified. Do not automate logins or download attachments. |
| [Bluelight](https://bluelight.co/careers) and [SimSpace](https://simspace.com/careers/) | Employer career pages and public ATS boards. | Use only reviewed board endpoints. No crawling of company web pages or interpretation of private APIs. |

For manual-only sources, follow the official portal yourself. Import only material you may store, using a direct public HTTPS posting link without session data. If there is no suitable link or permission, leave the listing on the portal. No automated connector should be inferred from a manual link.

## Regression checks

Run the [isolated Compose suite](DEPLOYMENT.md#isolated-integration-tests). The fixture server replaces all three adapters. Tests cover provider scoping, original links, secondary locations, private listings, duplicates, malformed reads, rate limits, removal and reopening. Chromium 159 exercised the two new example forms, review and enablement, a combined fixture search, source filters, original link, availability date and PIEP confirmation. No external form was submitted.
