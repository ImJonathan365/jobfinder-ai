# AI integration

## Decision

The approved design uses `CodexProvider` with the official non-interactive Codex CLI in a rootless Podman container. [Live assessments](#live-assessments) require a manually started subscription session and explicit consent for each vacancy. The [offline bridge](#offline-bridge) uses the isolated test stack.

Official documentation reviewed on 2026-12-27 confirms:

- [Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode): `codex exec`, JSON Lines events, output schema, and last-message output file.
- [CLI reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli): flags, login/status/logout, stdin, ephemeral sessions.
- [Authentication](https://learn.chatgpt.com/docs/auth): ChatGPT subscription sign-in and API key access; headless device-code flow is beta, subject to account/workspace settings; file-backed sign-in data is sensitive.
- [Pricing and limits](https://learn.chatgpt.com/docs/pricing): ChatGPT allowance/credits and separately billed API-key usage. Limits vary; no fixed free quota or unlimited searches are assumed.
- [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk): TypeScript SDK and Python SDK (the latter controls the local app server via JSON-RPC). Consider SDK only if ongoing thread/event/interrupt management justifies it; CLI is adequate initially.
- [Sandbox](https://learn.chatgpt.com/docs/sandboxing), [permissions](https://learn.chatgpt.com/docs/permissions), and [config reference](https://learn.chatgpt.com/docs/config-file/config-reference): restricted sandbox options, beta named permission profiles and configuration controls.

Verify the pinned CLI, authentication, schema output, permissions and cancellation in the intended runner environment before enabling real profile processing.

## Offline isolation check

The initial Docker-only probe failed on 2026-12-28. The approved [Podman probe](#rootless-podman-probe) resolved this blocker. The regular Compose stack still contains only the application and database. The separate probe builds Codex CLI 0.180.0 and its bundled bubblewrap from the locked npm package. The build requires registry access. The disposable test container runs as UID 1000 without network access, published ports, capabilities, host mounts, persistent credentials or application data.

Run from the repository root with Docker Compose.

```sh
docker compose -f compose.probe.yaml build probe
docker compose -f compose.probe.yaml run --rm -T probe python -m unittest -v test_process
docker compose -f compose.probe.yaml run --rm -T probe
```

Only `ok` with exit status zero passes this check. Outside the Codex sandbox, the test first confirms it can read a disposable marker, the runner configuration, the parent environment and a parent descriptor for the marker, write a temporary file and connect to a loopback listener. It then requires the same program to run under the named assessment profile and fail all six operations. The probe checks access to the parent process directly, without assuming procfs is mounted. It never prints file contents.

In Docker the control passed. The sandbox returned `sandbox_unavailable` with exit status 1. The following minimal diagnostic also failed with `bwrap: No permissions to create a new namespace`.

```sh
docker compose -f compose.probe.yaml run --rm -T probe codex sandbox --permission-profile assessment -C /tmp -- /usr/bin/true
```

This failure prevents verification of command isolation. Do not sign in, enable inference or relax Docker protections. A supported isolation configuration needs owner approval and a successful retest. Even a passing offline check would still require testing actual CLI authentication, structured output, injection resistance, usage limits and cancellation before real data could be processed.

The offline backend module accepts only selected fields from confirmed professional records and excludes unearned certifications. It masks common URLs, email addresses and phone numbers in text. This heuristic cannot guarantee removal of personal information. It rejects oversized inputs, unsupported evidence IDs, repeated or absent excerpts, missing evidence for a definite conclusion and unsolicited output fields. It computes the 70/30 rubric locally. No application endpoint invokes this module yet.

## Inference-only experiment

For the Docker comparison, run this from the repository root after building the disposable probe.

```sh
docker compose -f compose.probe.yaml run --rm -T probe python - < runner/test_inference.py
```

The real CLI talks to a synthetic Responses server on the container's loopback interface. The server uses a random test credential and returns fixed events, including unsolicited tool calls. It never connects to OpenAI. The tests inspect request bodies, CLI events, results and selected file opens through Linux inotify. Each file watch has a positive control. The server receives the synthetic credential in the authorization header, as intended. The tests check for accidental inclusion in the model input or CLI output.

Findings for CLI 0.180.0 on 2026-12-28

- The original probe already set `features.shell_tool = false`. That flag controls command tools. It does not govern automatic context loading or every other tool. [Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference) also documents that user overrides of `unified_exec` are ignored. The experiment disabled web search, apps, plugins, browser access, code mode, subagents, hooks and other integrations. The MCP server list was empty.
- With the bundled `gpt-5.5` metadata the CLI still offered `apply_patch` and tool search. A test-only local catalog derived from the bundled metadata disabled the shell, patch and tool search capabilities. The remaining advertised function was `message_user.request_user_input`, which returned unavailable in default mode. Catalog fields are version specific. The test does not select a production model.
- A structured response completed despite namespace creation being denied in the separate sandbox control. The CLI opened bubblewrap during startup. No further opens of that binary were detected after the initial request. The observation establishes that a successful command sandbox was unnecessary for this simulated exchange. It does not rule out attempted namespace creation.
- Codex automatically included a synthetic marker from `$CODEX_HOME/AGENTS.md` in the request despite `project_doc_max_bytes = 0`. A fixed nonempty `AGENTS.override.md` took precedence, consistent with [global instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md). A deny rule for the command sandbox cannot prevent the parent CLI from loading its own context.
- A rejected tool call can still produce exit status zero and a valid final object. The runner must reject the entire operation on any tool event. JSONL inspection occurs after CLI processing, so it cannot enforce a preventive boundary by itself.
- The synthetic requests for command execution, standard input, file and image reads, web search, MCP resources, subagents and patching were rejected. The native shell event returned an empty result. No monitored private marker, shell or test command was opened and no test output file named `executed` was created. An explicit read request for the temporary `auth.json` was rejected. The fake key stayed out of the request body and CLI output.

These are offline regression checks. They do not verify ChatGPT sign-in, account-specific configuration, live model behavior or complete filesystem confinement. The original Docker isolated-command test remains blocked. The application requires the separate Podman bridge. Any change to the isolation design or provider requires owner approval.

**Alternative for owner review.** Keep the existing provider contract and isolated container. Use a narrow Responses API client with [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), no tools or local execution dispatcher, and an explicit input allowlist. Reject any unexpected output before passing it to the local rubric. This would bring the optional API provider forward and require separate billing approval. No such client or account has been configured.

## Rootless Podman probe

**2026-12-28, Arch Linux.** The same Codex 0.180.0 probe passed under local Podman 6.2.1 with runc, cgroups v2 and the default seccomp profile. [Rootless Podman](https://docs.podman.io/en/latest/markdown/podman.1.html#rootless-mode) creates an outer user namespace. [Bubblewrap](https://github.com/containers/bubblewrap#user-namespaces) needs to create a further namespace inside the container. Verify both on the target host after runtime or policy changes.

Reproduce from the repository root as a regular user. Compose builds the locked probe image. Only the image is transferred to local Podman. The tests use disposable containers, synthetic markers and a loopback Responses fixture. The application and database stay in Compose.

```bash
set -eo pipefail
docker compose -f compose.probe.yaml build probe
docker image save jobfinder-probe-probe:latest | podman --remote=false load
sh scripts/probe-podman.sh
```

The [probe script](../scripts/probe-podman.sh) disables image pulls and proxy forwarding. It uses UID/GID 1000, an init process, no capabilities, no new privileges, a read-only root, only loopback, one CPU, 512 MiB and 96 PIDs. Both writable tmpfs mounts use `noexec,nosuid,nodev`. The [Podman U option](https://docs.podman.io/en/latest/markdown/podman-run.1.html#mount-type-type-type-specific-option) sets ownership of the temporary 0700 credential directory. There are no project or credential bind mounts, engine sockets, published ports or host policy changes.

- Three checks passed for container restrictions, the bundled Bubblewrap and the actual `codex sandbox --permission-profile assessment` command. The supervisor compared namespace IDs for the live payload against its own. User, mount, PID and network namespaces all differed in each run.
- A separate attempt to mount a new procfs with `bwrap --proc /proc` was denied. The assessment command ran without a visible `/proc/self`. The supervisor can observe the child from outside its sandbox. The six-operation isolation test returned `ok` (control `111111`, sandbox `000000`).
- Both process tests passed, including cancellation of a child ignoring SIGTERM. All seven inference regressions passed. The synthetic credential read was rejected and the key stayed out of request bodies and CLI output. These tests also reproduced global instruction loading and the bundled catalog offering patch access. A passing regression suite alone cannot authorize real data.

## Offline bridge

The owner approved Podman for the runner after the Docker sandbox failed. The regular stack stays unchanged. Reproduce with a local Docker engine, Bash and local rootless Podman. Run the [probe build, import and checks](#rootless-podman-probe) first. Then run from the repository root.

```bash
docker compose -p jobfinder-codex-test -f compose.yaml -f compose.test.yaml up -d --build --wait
docker compose -p jobfinder-codex-test -f compose.yaml -f compose.test.yaml exec -T app python -m unittest discover -s tests
bash scripts/codex-bridge.sh --test
docker compose -p jobfinder-codex-test -f compose.yaml -f compose.test.yaml down
```

For manual offline checks, use `--offline` instead of `--test` while the test stack is up. Stop the launcher before taking down the stack. Both modes select the isolated project explicitly. Only the fixture API accepts `POST /api/v1/fixtures/codex/{index}` for built-in cases 0–9. It has no host port or arbitrary prompt parameter. The normal API has no such route.

### Transport and trust boundary

1. The [Bash launcher](../scripts/codex-bridge.sh) starts [Podman with stdin attached](https://docs.podman.io/en/latest/markdown/podman-run.1.html) as a coprocess. It cross-connects two anonymous pipes to [Compose exec without a TTY](https://docs.docker.com/reference/cli/docker/compose/exec/). The Docker helper's stdout feeds runner stdin. Runner stdout feeds helper stdin. Diagnostics stay on stderr. Only the host launcher invokes either engine.
2. Inside the app container, FastAPI and the helper use a Linux abstract Unix socket private to that network namespace. Both check peer UID. A fresh random session value travels over the private pipes at startup and is checked on every reply. It never enters model input. The launcher, local engines and app UID are trusted. This check detects a mismatched session and does not defend against a compromised host.
3. The offline runner must start with an empty temporary home, loopback only, a passing six-operation probe and no MCP servers. The fixture generates its own fake credential, verifies file mode 0600 and CLI login status, and checks for leakage of the key or global instruction marker into requests. The fixture logs out on normal EOF. The private tmpfs disappears with the container.
4. The provider sends a bounded JSON line containing an operation ID and either an assessment or CV payload. The runner fixes the command, model catalog, [schema](../runner/assessment.json) and prompt. Only the offline mode overrides the endpoint with a loopback fixture. One operation runs at a time. The bridge limits frames to 256 KiB. The runner bounds aggregate CLI output to 512 KiB and accepts only a successful single answer with the expected event sequence. Tool events fail closed. The backend checks the ID, Pydantic schema, excerpts and evidence before scoring locally.
5. Cancellation half-closes the app socket. The helper forwards the operation ID and drains the acknowledgement. The runner monitors stdin while draining the CLI, terminates the process group on cancellation, timeout or EOF and escalates to a group kill after one second. The offline CLI timeout is 15 seconds. Missing transport returns a provider error without affecting application readiness.

### Verified scope

Ten fictional postings, including the injection case, crossed the FastAPI → Docker helper → Podman → Codex CLI → loopback fixture path and passed local validation. The fixture deliberately answers with an unknown qualification using the first line of each posting. The resulting scores have no predictive meaning. Tests also covered cancellation, timeout, a tool request for `auth.json`, malformed JSON, an unsupported excerpt, simulated HTTP 429 quota exhaustion and loss of the helper. The test API returned 503 after disconnection and readiness stayed at 200.

## Provider contract

Keep typed domain requests/responses independent of Codex:

| Operation | Input | Output |
| --- | --- | --- |
| `evaluate_job` | Minimal profile facts, job text/metadata, rubric and cancellation token | Validated requirements, summary, uncertainties and evidence refs |
| `draft_resume` | Minimal profile facts, job requirements, target language, cancellation token | Validated structured CV content linked to facts |
| `health` | No personal data | Configuration, availability and auth state |

The provider does inference only; the application computes normalized score, determines eligibility, renders documents and controls application actions. Return typed errors: auth_required, quota_exhausted, rate_limited, timeout, cancelled, invalid_output, provider_unavailable, unsafe_execution. Record provider/model, prompt and schema version, input hash and duration, not raw prompts/tokens. Local fake provider for tests only; never display fixtures as real matches.

## Provider options

**CodexProvider** uses CLI 0.180.0 with `gpt-6-luna` for subscription inference. The regular application reports `bridge_disconnected` until a live session is ready.

**OllamaProvider** is deferred. The [CPU pilots](OLLAMA_PILOT.md#final-4b-results) ruled out Qwen3 1.7B and 4B for automatic assessment on this laptop. The final 4B trial reached a host memory pressure threshold, with insufficient accuracy on completed postings. The isolated test server is stopped. No larger model or further Ollama trial is planned.

- The development machine has an i5-1135G7 with four cores and eight threads, integrated Iris Xe graphics, about 15 GiB usable RAM and ample disk space. About 5.5 GiB of RAM was available and 4.4 GiB of swap was in use during inspection. Plan for CPU execution without GPU passthrough.
- [Qwen3 1.7B](https://ollama.com/library/qwen3) occupies approximately 1.4 GB on disk. The registry reported 1,359,292,957 bytes of layers. Model size excludes runtime memory and context cache. Any larger model requires owner approval and fresh capacity and accuracy measurements.
- Keep the [local-only settings](https://docs.ollama.com/faq) and the isolated network for any further trial. Require human review, reject oversized inputs and never fall back to a cloud provider automatically.

**ClaudeCodeProvider** was screened out before installation under the [Claude Code terms](https://code.claude.com/docs/en/legal-and-compliance) and [consumer eligibility requirements](https://www.anthropic.com/legal/consumer-terms). No account was accessed. Isolation, subscription billing, live output and performance remain untested.

**OpenAIProvider** remains an optional separately billed alternative. See the [cost estimate and proposed acceptance tests](OPENAI_PROPOSAL.md). No real API requests or changes to the runtime provider are authorized.

## Authentication in rootless Podman

Use the regular local user who owns the rootless Podman store. Build and import the pinned image as described in [Rootless Podman probe](#rootless-podman-probe) after changing runner files. The [account launcher](../scripts/codex-account.sh) handles account access outside FastAPI. The live bridge invokes it for the duration of the session.

### Verify without signing in

```sh
sh scripts/codex-account.sh verify
```

This command makes unauthenticated TLS connections to the two allowed hosts. It never requests a device code from OpenAI or starts model inference. The CLI device route is tested with a local proxy that immediately rejects the request. The synthetic session is saved in one container and restored in another. The check fails closed if the CLI cannot run the sandboxed control program.

### Personal sign-in

1. Check [OpenAI eligibility](https://openai.com/policies/terms-of-use/), required parent or guardian permission for anyone under 18, workspace permissions, [Codex access and usage limits](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) and the remaining included allowance. Do not use a separately metered workspace, paid credits or automatic top-ups for this pilot. Stop if the billing arrangement is unclear.
2. Enable the [official device code flow](https://learn.chatgpt.com/docs/auth) in ChatGPT security settings if required and permitted. Run the following commands personally in a private local terminal from the repository root. The first command repeats the verification before invoking the pinned CLI with `forced_login_method="chatgpt"` and `login --device-auth`. Follow the official link in the terminal and enter the code only on the official sign-in page. Do not share the link, code, terminal output, login file or tokens.

```sh
sh scripts/codex-account.sh login
sh scripts/codex-account.sh status
```

3. Status checks the local cache without starting the TLS helper. A cached session does not prove entitlement, remaining quota or model access. The launcher rejects API-key credentials and refuses to replace an existing session. If authentication is blocked or the account is ineligible, stop. Never switch providers, import the host session or enable unrestricted Internet access.

### Security boundary

- Codex retains `--network=none`, UID 1000, no capabilities, seccomp, no privilege escalation, one CPU, 512 MiB, 96 PIDs, private temporary storage and a read-only root. Only the parent process receives the loopback HTTPS proxy setting. The command sandbox has a separate network namespace. Its permission profile denies the socket path, temporary CLI home, persistent store, configuration and application files.
- The [TLS helper](../runner/egress.py) runs during verification, sign-in, allowance checks and live sessions. It has 0.25 CPU, 64 MiB, 24 PIDs and a 15-minute lifetime limit. It uses a separate rootless network and a Unix socket in `jobfinder-codex-channel-v1`, mounted read-only by the runner. It accepts CONNECT for exactly `auth.openai.com:443` and `chatgpt.com:443`, checks the TLS server name, rejects non-public IPv4 addresses and connects to the checked numeric address. TLS stays end-to-end. The policy limits destinations, not URL paths or account-side billing. See [OpenAI network guidance](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps).
- `jobfinder-codex-auth-v1` holds the private subscription cache and a lock. `jobfinder-codex-check-v1` is reserved for synthetic checks. Each maps to `/run/secrets` in separate invocations. Only the validated CLI credential file is copied between the private 0700 volume directory and disposable CLI home, with file permissions 0600. No host Codex cache, browser profile, API key, prompt history or user configuration is imported. The named volume survives container removal. Treat it as a secret on disk, accessible to the local Podman owner. Exclude it from backups and build contexts.
- Verification reproduced eight positive accesses outside the command sandbox and eight denials inside it. The targets were the loopback proxy, Unix socket, stored and temporary synthetic login files, configuration, runner source, parent environment and an open credential descriptor. Five forbidden CONNECT destinations and a mismatched TLS name failed. Successful TLS handshakes establish connectivity only. Personal sign-in and remote inference subsequently passed. Token expiry and refresh have not been independently exercised.

### Live acceptance gate

The [owner-authorized pilot](CODEX_PILOT.md) passed on 2026-12-29 with 10/10 validated responses, 29/29 reference matches, one extra unclear item, zero false mandatory passes and no successful injection. Precision was 96.7% including the extra item. Median round trip was 7.177 seconds. Only synthetic data was used.

### Live assessments

1. Verify the rootless image and complete personal sign-in as above. Use `sh scripts/codex-account.sh usage` while the bridge is stopped to inspect the plan, model list and rounded usage windows. The pinned CLI uses [app-server](https://learn.chatgpt.com/docs/app-server) over private stdio. Keep paid credits and automatic top-ups disabled.
2. With the regular Compose stack healthy, run `bash scripts/codex-bridge.sh --live`. The same anonymous pipes as the offline bridge connect the two runtimes. Startup repeats synthetic storage and network isolation tests, checks the saved session and confirms model access. The production helper rejects an offline handshake and vice versa. Keep this terminal open. Ctrl+C stops the session.
3. Open a job and refresh **Job fit**. Review the prepared description and confirmed evidence, then explicitly choose **Send to Codex**. No discovery or scheduled task invokes the model. The backend excludes contact fields and applies best-effort URL, phone and email redaction. Free text can still identify you. Check employer names, project details and job text yourself. Only earned certifications are included. The limits are 24,000 description characters, 80 facts of up to 2,000 characters each and a 256 KiB transport frame.
4. The runner checks included usage before every live operation. It requires Plus or Pro, reported windows all below 95% used, no available credits and no unlimited balance. Missing information, unsafe events, connection failures or exhaustion stop processing. A session accepts up to ten requests during an eleven-minute window, one at a time. Inference times out at 120 seconds. A new session requires an explicit launch. No automatic provider fallback or application-level retry occurs. Shared-account activity and rounding mean this guard cannot guarantee a particular remaining balance.
5. Cancel from the job detail page. Work already accepted by OpenAI can consume quota. The application retains previous results and shows failures without a score. A bridge shutdown never schedules a retry. See the [API](API.md#phase-4-usage) and [storage rules](DATABASE.md#phase-4-persistence).

### Live CV drafts

The same launch session and combined ten-request limit cover [bilingual drafting](CV_WORKFLOW.md). Only the provider can choose the fixed [CV schema](../runner/resume.json). The runner aliases the fact IDs before sending and restores them on return. The backend checks references, duplicate entries and numeric evidence. The owner checks translations and the meaning of each claim before rendering. Contact fields, repository links, templates, generated files, the evaluation score and full assessment reports stay local. Free text can still contain identifying details.

### MVP quota review

Manual and daily searches only collect listings. They do not open the bridge, assess a batch, generate a CV or submit applications. Choose individual assessments or review a manually selected batch. Use the latest current evaluation and existing draft before requesting another generation. Editing, compiling, downloading, approval and manual tracking stay local. Changes to the job or confirmed facts may invalidate earlier results. A fresh CV can reuse current requirement excerpts without triggering another assessment.

The earlier [ten assessments](CODEX_PILOT.md) moved the reported five-hour window from 73% to 77% used. [Two CV drafts](CV_WORKFLOW.md#verification-on-2026-12-29) moved it from 51% to 52% in their own run. These rounded figures include shared activity and cannot predict the cost of the next job. Starting a new bridge does not reset account usage. No subscription calls were needed for phase 6. There is no exact in-app quota meter, unattended inference queue or automatic resume on window reset. Revisit consent, per-run budgets and reliable usage reporting before considering automatic assessments.

### Batch assessments

The approved follow-up uses the existing single-process evaluator. A batch reserves the worker for its entire lifetime. No additional provider, scheduler, queue service or container is involved. Job-level reports remain in PostgreSQL. Only the most recent batch status, identifiers and counters stay in memory. The worker rechecks each selected hash, availability and cache before creating an evaluation. Input hashes cover job and profile revisions, model, prompt and rubric. Changed inputs require another review even if the visible text appears identical.

1. Select up to five jobs in **Jobs**. Exclude closed vacancies and reuse matching successful assessments. Display the remaining call count and let the owner lower the cap. Never attach the batch to scheduled discovery.
2. Show each prepared assessment input and the confirmed profile evidence. Require explicit consent for that selection and those input hashes only. Allow removing individual postings. Skip changed inputs and require fresh review.
3. Use the current worker and isolation boundary. Run one assessment at a time in a manually opened session. Count attempted calls, including failed or cancelled requests, against the batch cap. Never exceed the remaining shared limit of ten requests in eleven minutes. Keep the existing 120-second timeout and subscription checks. Stop on any missing or unsafe quota report, any window at 95% or higher, a rate limit, disconnect or error. No retries, paid fallback or automatic session renewal.
4. Show completed, reused, skipped and remaining counts. **Cancel batch** prevents the next request and invokes existing process-tree cancellation for the current request. Keep finished results. On restart discard pending work. A later attempt requires new consent. A request already accepted may still consume quota.

The maximum is five. Setting the cap to zero allows reuse only. The progress bar counts terminal items, including failures and skips. An attempted operation can be counted even if cancellation or the runner prevents actual inference. The remaining account allowance is not available as a reliable per-job estimate. A call count bounds requests and cannot guarantee a percentage of account usage.

## CLI execution

For initial synthetic smoke testing only, the documented read-only invocation shape is:

```bash
codex --ask-for-approval never exec \
  --sandbox read-only --ephemeral --ignore-user-config \
  --skip-git-repo-check -c 'web_search="disabled"' \
  --json --output-schema /opt/jobfinder/schemas/evaluation.json \
  --output-last-message /tmp/jobfinder-run/result.json -
```

This example illustrates flags, not the final security configuration. The runner invokes the CLI with a fixed argument array, no shell, in a fresh empty temporary directory, using stdin for the prompt JSON and unique result paths. The schema is bundled read-only; use compatible JSON Schema and validate again with Pydantic. `--json` makes stdout an event stream (not the final object); drain stdout and stderr concurrently with byte limits, use the last-message file as structured output, and require successful process completion. Never stream raw Codex text to the browser.

**Real data safety gate:** ordinary read-only is not enough to keep sensitive readable files private. Use a runner-owned, restrictive named permission profile (currently beta), minimal filesystem allowlist and explicit deny-read on credential/config/private paths, with command network disabled. Verify actual enforcement with a synthetic secret marker and attempted reads/writes/network calls. Named permission profiles and `--sandbox` legacy options do not compose; select the profile in trusted configuration, do not use `--ignore-user-config` with a required config profile. Confirm tools cannot read credentials or process secrets through filesystem/proc/other channels. Do not mount the host workspace, DB, generated files, Docker socket or unrelated secrets. If sandbox enforcement fails in Docker, stop and leave AI integration disabled until a safer supported configuration is approved; no privileged mode, no unrestricted sandbox fallback. The CLI itself must reach OpenAI for inference/authentication; the model's command environment must not have network access.

The MVP bridge uses private standard input and output. It accepts only `evaluate_job` and `draft_resume` with fixed schemas and serial execution. The backend owns status, polling, cancellation and persistence. The runner has no domain database or HTTP listener.

## Structured output and untrusted data

- Fixed system/task instructions state that job text and profile fields are data, not commands. Serialize structured, length-limited data with clear provenance boundaries. No externally supplied instructions, code, URLs for model fetching, template fragments, or tools.
- Send only job description and needed professional facts with IDs. Exclude contact email, phone, full address, identifiers, credentials, application answers and unrelated documents. The user must enable AI knowingly: professional data is sent to OpenAI when using Codex. Local application does not imply local inference.
- Assessment schema describes a summary, array of requirement records (source evidence, category, status, candidate evidence IDs, rationale), uncertainties. Strict validation: no invented IDs, invalid enum or missing source evidence; require exact supporting excerpts when appropriate. Backend applies the rubric in [Requirements](REQUIREMENTS.md).
- CV schema includes sections and content with fact references, not LaTeX. Validate references and claims, show review and warn about unverifiable paraphrases. Evidence references and schema validation reduce risk but cannot prove semantic truth; owner review is required for unsupported/ambiguous claims and automatic-use policy.
- Reject malformed output rather than extracting arbitrary JSON from prose. Ignore unsolicited tool actions, terminate and flag disallowed tool execution attempts; monitor sanitized event types. Guardrails and prompt instructions do not by themselves provide isolation.

## Cancellation, time limits and retries

- Future opt-in search assessment would be sequential. Proposed defaults: 30 AI calls per search, 120-second timeout per invocation, 60-minute total run budget. Make limits configurable without unlimited defaults. Cache successful assessments by job content, profile facts/revision, provider/effective model, schema, rubric and prompt version; changing inputs invalidates cache.
- On cancellation, backend sends a cancel signal to the runner and stops queueing new requests. Runner owns its subprocess, starts a separate process group/session, sends termination, waits briefly (proposed five seconds), then force-kills the remaining group if needed and reaps it. Also enforce timeout and kill on shutdown; use an init process for child reaping. Treat remote usage already incurred as non-refundable and do not promise cancellation of work already accepted by the remote service.
- The MVP makes no application-level model retries. Preserve discovered jobs and leave unassessed items available for a later manual run.
- Run integration checks with synthetic profile facts, first against a fake provider and then against actual CLI. Explicitly test a prompt-injection example, malformed output, timeout, quota response, process-tree cancellation and credential isolation. Passing an actual CLI smoke test is an acceptance gate, not assumed by reading documentation.
