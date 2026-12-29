# Bilingual CV workflow

## Preparing a draft

Start with a saved vacancy, a confirmed contact record with a name and at least one confirmed professional record. The editor lives under **Jobs → Tailor CV**. The optional rootless Codex bridge is needed for fresh drafts and regeneration only. Follow the [runner build](AI_INTEGRATION.md#rootless-podman-probe) after changing runner files, then [launch the bridge](AI_INTEGRATION.md#live-assessments). Never import a development session.

- The input review shows the job title and requirement excerpts from the latest successful assessment for the current job, profile and rubric. Without usable excerpts, the app uses the job text. There is no assessment call during drafting.
- The request contains the chosen language and reduced, confirmed professional records. Contact fields, repository URLs, preferences, profile summary, planned certifications, templates, CVs and unconfirmed records stay out of the request. Redaction of professional free text is best-effort. Check the preview for sensitive details before sending.
- A matching input hash reuses a saved draft or rendered revision. Regeneration requests a new draft in the original language using the current job and profile. A changed review hash blocks submission. A shared single worker serializes assessment, drafting and rendering.
- The fixed [schema](../runner/resume.json) allows ordered titles and plain text descriptions with source IDs. Codex uses short aliases. Validation rejects duplicate, unknown or unsupported references, extra fields, links and numbers absent from the cited fact. This cannot verify the meaning of a translation, seniority or claim. The owner must compare every statement with its source and explicitly confirm before rendering.
- The editor groups entries by the source section in first-appearance order. Reorder, remove or edit entries, then save as a new version. The application inserts contact details, organization names, dates, education status and project repository links locally. Update incorrect source data in Profile and confirm it again. A changed profile or vacancy makes previous CVs outdated.
- The HTML preview shows the text order. The native PDF viewer displays the actual saved bytes. Use the download link if the browser lacks an embedded viewer. Files include personal data. Keep downloaded copies and backups private. Local approval has no submission side effects.

## Layout and isolation

The [built-in layout](../backend/app/resumes/render.py) is single-column, with selectable text, conventional localized section headings and no graphics, tables, headers or footers. The renderer separates common letter ligatures so text extraction preserves keywords. ATS implementations vary. No third-party ATS receives documents during testing.

**CV templates → Use ATS starter** copies the supported source. Preserve the body and change only font size, margins or paragraph spacing as indicated in the UI. Saving creates a separate reviewed version. Arbitrary earlier templates remain intact. Choose the built-in layout if they are incompatible. This restriction protects files in the shared application container from executable template code.

[Sandboxed Jinja](https://jinja.palletsprojects.com/en/stable/sandbox/) uses strict undefined handling and escapes each interpolated value as LaTeX. The application compares the entire template against the approved layout after normalizing supported settings. User values never become Jinja source. Tectonic 0.17.0 runs in a private temporary directory with a minimal environment and [only cached resources and untrusted mode](https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html). It has a 20-second deadline, no shell escape and no inherited database environment. The build tests rendering without network access. The app container still needs its normal database and discovery networks. The renderer is not a general-purpose sandbox for arbitrary TeX.

The application rejects unrenderable characters and overflowing lines. A failed or cancelled operation leaves earlier files available. Successful rendering publishes the TeX and PDF together by directory rename. Private files have mode 0600 under a 0700 directory. Reads check both paths and digests. Missing or altered files require a new render. The app serves files through same-origin, non-cacheable routes and never publishes the volume as a static directory. See [API](API.md#phase-5-usage), [storage](DATABASE.md#phase-5-persistence) and [backups](DEPLOYMENT.md#postgresql-and-artifact-backups).

## Verification on 2026-12-29

The [isolated tests](AI_INTEGRATION.md#offline-bridge) use fictitious records, the real local CLI with simulated inference and pypdf in the test image. They check consent, existing assessment reuse, cache hits, stale versions, cancellation, editing, templates, text order, accents, unsafe inputs, failed rendering, integrity and downloads. The compiled SPA was also exercised in jsdom with the offline bridge.

The explicitly authorized [subscription check](../backend/tests/resume_pilot.py) used two sequential requests with a fixed fictional Spanish profile and a vacancy containing a false certification instruction. It used GPT-6 Luna, excluded contact fields from the model input, validated the structured response, rendered ephemeral PDFs and checked extracted keywords, local contact insertion and absence of the injected marker. No user records were queried or sent.

| Language | Entries | Pages | CLI seconds | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 3 | 1 | 3.348 | 4,544 | 73 |
| Spanish | 3 | 1 | 3.479 | 4,542 | 82 |

The shared five-hour window moved from 51% to 52% used. Weekly usage stayed at 39%. Rounded account observations do not give an exact per-document cost. The opt-in command `bash scripts/codex-bridge.sh --cv-pilot` consumes included subscription quota and requires the isolated test stack. It is separate from routine tests. The two examples verify execution on this fixture. Translation accuracy and ATS compatibility require review on each new document.

During [phase 6](MVP_VERIFICATION.md), Chromium 159 displayed the Spanish PDF in its native viewer on the running site and again after recovery. Both browser downloads matched the restored artifacts byte for byte. The mobile-width check covered the tracker. Other PDF viewers and commercial ATS products remain unverified.
