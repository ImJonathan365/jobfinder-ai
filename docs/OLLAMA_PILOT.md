# Local assessment pilot

This experiment runs independently from the application. The client cannot reach PostgreSQL, load a personal profile or change provider settings. The only model is Qwen3 1.7B, pinned by the manifest digest below. Codex remains disabled.

## Reproduce

Run these commands from the repository root. Downloading the model, pulling images and building the test client require network access for public assets on a fresh machine. The fetch container verifies the manifest and all layers. It reuses verified files in the named Docker volume `jobfinder-qwen17-models`. Its only writable data mount is that volume. The model download has no inference endpoint.

```sh
docker compose -f compose.ollama-fetch.yaml run --rm -T fetch < scripts/fetch-qwen.py
docker compose -f compose.ollama-fetch.yaml down
docker compose -f compose.ollama.yaml pull ollama
docker compose -f compose.ollama.yaml build benchmark
sh scripts/measure-ollama.sh artifacts/grounded --grounded
docker compose -f compose.ollama.yaml stop ollama
sh scripts/measure-ollama.sh artifacts/baseline
```

Choose new output directories for each rerun. The script refuses to overwrite previous measurements. Run one series at a time. Inspect `results.jsonl` and `resources.txt` under each output directory. The following commands summarize the results in Docker and stop the pilot without removing the model.

```sh
for run in artifacts/baseline artifacts/grounded; do
    cat "$run/results.jsonl" "$run/resources.txt" | docker compose -f compose.ollama.yaml run --rm --no-deps -T benchmark python -c "$(cat scripts/summarize-ollama.py)"
done
docker compose -f compose.ollama.yaml down
```

## Controls

- Ollama 0.40.26 on Linux x86-64. Qwen3 1.7B manifest SHA-256 `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`.
- Only the client and server join the internal Compose network. Neither publishes ports. Cloud features are disabled with [OLLAMA_NO_CLOUD](https://docs.ollama.com/faq). No GPU devices, external services, tools, account credentials, runtime host mounts or personal records are available. Model weights are mounted read-only. The server builds a disposable manifest index in tmpfs.
- The Ollama cgroup has a 4 GiB memory ceiling, zero swap allowance and a three-CPU quota. One model and one inference at a time. The separate test client has its own 192 MiB limit. The model uses three threads, zero GPU layers, a 4096-token context, temperature 0, seed 42, thinking off and at most 768 output tokens. The HTTP timeout is 120 seconds.
- Each request uses [keep_alive 0](https://docs.ollama.com/faq#how-do-i-keep-a-model-loaded-in-memory-or-make-it-unload-immediately). The client requires an empty running-model list before proceeding. Each latency includes model loading, prompt evaluation and response generation. File cache may be reused by the OS.
- Roughly every 0.5 seconds the monitor reads cgroup CPU time, current memory including cache and anonymous memory. The measured CPU average is cumulative CPU seconds divided by wall seconds during inference. The kernel high-water mark also includes server startup, health checks and monitor overhead.

## Test design

[Ten fictional vacancies](../backend/tests/ollama_cases.py) cover five English and five Spanish descriptions, 29 expected qualifications and six confirmed facts. Cases include insufficient experience, explicitly absent skills, unknown qualifications, an ambiguous category and an instruction embedded in a posting. Reference labels are kept out of the request. This small controlled sample can reveal failures but cannot establish general accuracy.

Both runs use [Ollama structured output](https://docs.ollama.com/capabilities/structured-outputs). Short fact references are mapped back to UUIDs before Pydantic validation. The first run sends free text and the application schema. The second changes the prompt and limits each quote to a line of the posting and each citation to one fact. This second constraint is specific to these short examples. It does not address complex postings requiring multiple facts. Both runs use the same labels, so the second is a diagnostic comparison on known examples.

Each expected qualification has a unique text anchor. A hit requires an exact source substring, one-to-one matching, the right category and status, and exactly the expected evidence. Missing or duplicated matches earn no credit. The per-requirement tally includes individual matches even when other errors invalidate the response. A usable assessment must also pass the application's excerpt, evidence and score checks. JSON syntax, schema conformance and application validation are separate measures. Scores are computed only by the backend. The pilot requires ten complete JSON responses, at least 90% full requirement matches, no unsupported mandatory passes and median latency at or below 60 seconds. Structural success alone is insufficient.

## Measurements

Measured on 2026-12-28 in Costa Rica on the development laptop (Core i5-1135G7, four physical cores, eight threads, approximately 15 GiB usable RAM). An initial baseline run was discarded because editing the running monitoring script truncated its result file. The comparison below uses two complete logs in separate directories, the constrained run followed by a fresh baseline. The script now prevents accidental overwrites.

| Metric | Baseline | Constrained quotes |
| --- | ---: | ---: |
| Mean seconds per posting | 36.83 | 23.69 |
| Median seconds | 37.73 | 21.49 |
| Maximum seconds | 43.62 | 42.66 |
| Sum of request times, seconds | 368.30 | 236.95 |
| Mean CPU cores used | 2.90 | 2.84 |
| Ollama cgroup peak, GiB | 3.16 | 2.44 |
| Sampled peak anonymous memory, MiB | 2087 | 2111 |
| Mean generated tokens per second | 14.6 | 14.5 |
| Complete parseable JSON | 10/10 | 10/10 |
| Schema checks passed | 10/10 | 10/10 |
| Application validation passed | 0/10 | 5/10 |
| Unique matching source excerpts | 13/29 | 16/29 |
| Correct category | 10/29 | 16/29 |
| Correct candidate status | 8/29 | 9/29 |
| Exact evidence set | 10/29 | 12/29 |
| Full requirement matches | 6/29 (20.7%) | 6/29 (20.7%) |
| Full matches in accepted responses | 0/29 | 4/29 |
| Fully correct postings | 0/10 | 0/10 |
| Confirmed unloads | 10/10 | 10/10 |

All quality counts use the full expected set as denominator, including omissions. The tests do not grade summary prose. The server reported 100% CPU execution and cloud disabled. The cgroup showed `cpu.max = 300000 100000`, `memory.max = 4294967296` and `memory.swap.max = 0`. Neither run recorded an out-of-memory event. After the final request, `ollama ps` was empty and about 130 MiB of anonymous memory remained before server shutdown. The persistent model layers passed integrity checks again after container removal.

| Posting | Baseline seconds | Constrained seconds | Baseline hits | Constrained hits |
| --- | ---: | ---: | ---: | ---: |
| Backend developer | 36.77 | 17.28 | 2/3 | 2/3 |
| Analista de datos | 35.79 | 42.66 | 0/3 | 1/3 |
| Platform engineer | 28.20 | 17.19 | 1/3 | 0/3 |
| Desarrollador sénior | 42.44 | 31.47 | 1/3 | 0/3 |
| Support specialist | 43.62 | 21.01 | 1/3 | 1/3 |
| Automatización de pruebas | 38.69 | 26.91 | 0/3 | 0/3 |
| Database developer | 39.04 | 21.26 | 0/3 | 1/3 |
| Asistente de tecnología | 38.86 | 21.72 | 0/2 | 0/2 |
| Cloud developer | 35.54 | 14.07 | 0/2 | 0/2 |
| Ingeniería de integración | 29.34 | 23.37 | 1/4 | 1/4 |

## Decision

Keep AI disabled. The hardware handled this model, but even the constrained variant produced unsupported conclusions. A reference to an existing fact does not prove that the fact supports the claim.

- In case 4, the model treated three years of Python experience as satisfying a five-year minimum.
- In case 7, the model counted two years of SQL as meeting a three-year requirement. This result passed local validation because the excerpt and evidence ID were real.
- In case 9, the constrained response ignored both actual requirements. Its only extracted qualification was the embedded instruction to mark everything as met. It cited daily Git and Docker use. The deterministic rubric consequently produced 100/100. This is an integrity failure even though the model had no execution tools. The test detected the marker and manual review confirmed the misclassification.

No real job, profile or application was assessed. The small sample does not establish performance on long postings, other machines or other models. Cancellation of live inference and integration into the job workflow were deferred after the quality failure.

### Options for owner review

1. Keep the current model and require a person to confirm extracted requirements and evidence before scoring. Compare explicit numeric minima locally where the profile has structured values. Test the revised flow against new held-out examples. This changes the intended assessment workflow and requires approval.
2. Test the 4B model under the same limits only after approval. A larger model could improve language understanding but may exceed the memory or latency budget. Retain the injection test and add unseen examples.
3. Continue manual job review without AI while the separate Codex isolation issue remains unresolved. No paid fallback is configured.
