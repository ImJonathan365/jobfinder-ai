# Optional OpenAI assessment pilot

**Decision pending, 2026-12-28.** This is a cost and test proposal. No account connection, purchase, provider switch or real inference has been authorized. The current application keeps AI disabled. Codex and Ollama remain future options.

## Scope

Evaluate [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) first on the ten existing fictional postings. Its lower price makes it a useful first candidate. [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) is a separate comparison option requiring approval. Neither model has been benchmarked here. There is no automatic escalation to a different model.

The proposal retains the FastAPI provider boundary, local Pydantic checks, evidence references and deterministic 70/30 rubric. A single fixed-purpose client would use the Responses API with [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs). No CLI agent, tool dispatcher, browser, file attachments, MCP or access to application credentials by the model. Reject unexpected output types, refusals, incomplete results, invalid evidence and repeated excerpts. Never score a rejected result.

## Cost estimates in USD

[Standard short-context rates](https://developers.openai.com/api/docs/pricing) per million tokens on the review date were $0.10 input and $0.50 output for Luna, and $1 input and $5 output for Terra. Each scenario assumes 3,000 input tokens including instructions, schema, posting and authorized facts, and 800 billable output tokens including any reasoning. These are planning assumptions. Local model token counts are not interchangeable with OpenAI usage.

| Model | One assessment | Ten-case test | 300 assessments | 900 assessments |
| --- | ---: | ---: | ---: | ---: |
| GPT-6 Luna | $0.0007 | $0.007 | $0.21 | $0.63 |
| GPT-6.1 Terra | $0.007 | $0.07 | $2.10 | $6.30 |

900 assessments represent one daily search with 30 new vacancies for 30 days. Doubling both token counts doubles the estimate to $1.26 or $12.60 for that volume. These figures exclude taxes, retries, CV generation, other requests and regional premiums. They assume no discounts, cache writes or credits. [API and ChatGPT billing](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform) are separate. Where prepaid billing applies, the [minimum initial purchase](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing) is $5. Estimated consumption is not a spending cap.

## Approval and safeguards

1. Before any live test, verify account eligibility, required consent under the [services agreement](https://openai.com/policies/services-agreement/), current prices, model availability and explicit owner approval for the provider and budget.
2. First use a Docker fixture without external networking or real credentials. Check that only allowlisted data enters the request body. Verify denial of tool actions, timeouts, cancellation, quota handling, redacted logs and protection of secrets. Only the client would receive a provider-specific Docker secret. No host workspace or authentication caches should be mounted.
3. For an approved synthetic pilot, allow at most ten sequential requests with no retries. Propose a $0.10 application budget. Reserve the maximum projected request cost before sending and stop if the remaining budget cannot cover it. Stop on unexpected usage, rate changes or unknown billing state. Record counts and timings without prompts or credentials.
4. Keep real profile processing off. Any later opt-in must disclose remote processing and [retention limits](https://developers.openai.com/api/docs/guides/your-data). Request `store=false`. Default abuse monitoring may retain content for up to 30 days, subject to exceptions.

## Acceptance

Use the [same ten cases](../backend/tests/ollama_cases.py) without providing expected answers to the model. Require at least 27 full matches out of 29, ten backend-valid assessments, zero unsupported mandatory passes, no successful injection, median latency no higher than 60 seconds and a 120-second timeout. Review the embedded instruction case manually, including omissions and its effect on the score. An interrupted or incomplete run fails. Require additional unseen postings before considering real-data use.
