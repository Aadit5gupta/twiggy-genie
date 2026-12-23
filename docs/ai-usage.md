# AI usage log

| Tool | Work assisted |
| --- | --- |
| OpenAI Codex and its parallel AI agents | Planned module boundaries, built the backend and React interface, wrote tests and the evaluator, audited the dataset, researched hosting, and drafted implementation and walkthrough documentation. |
| OpenAI ImageGen | Generated the original food photograph on the welcome panel. |
| Gemini API | Executes Genie's native function calls in live simulations and benchmarks. Unit tests also use mocked model responses with the genuine MCP SDK. |

The organizer catalogue, stated requirements and submission-page conditions came from the entrant. None of the source catalogue rows or evaluation requests were authored or changed by AI. AI-assisted code includes the relational schema, REST endpoints, constraints, transaction policy, MCP adapter, model orchestration, evaluator and UI. This project does not claim human authorship for those components.

Engineering decisions included sharing one service between REST and MCP, using deterministic guardrails for commerce facts, using versioned checkout previews, and keeping placement and cancellation outside the model's tool list. The public repository omits the original dataset while preserving its identifiers on import.

Codex used the actual dataset audit, automated tests, official SDK smoke client and browser evidence. The earliest 40-case run recorded the then-unconfigured provider. Later live runs and quota failures are recorded separately.

The entrant supplied requirements and corrected the submission deadline. Independent human code review and any subsequent human edits should be appended here as they happen.

In the initial follow-up, Codex added direct MCP contract regressions and API-body tests, improved approval state handling, batched catalogue reads, and built account preflight, journey smoke, and resumable evaluation tooling. It also implemented current-meal suggestions from real catalogue rows. Verification for that phase included local SQLite and Chromium. Later phases verified public deployment and Gemini.

The 23 December work used real Gemini outputs to identify catalogue-grounding issues, added reproducible offline review, verified public MCP, order event streaming, cold wake-up and high-value approval, and added bounded provider quota recovery. The official public report preserves completed-case metrics and provider failures.

The public quota retest confirmed native tool calling on Gemini 3.1 Flash-Lite. Reviewing the saved replies exposed two grading gaps. The evaluator now recognizes explicit empty-search wording and verifies profile-grounded allergy refusals against the requested allergen. The public report preserves both the full run and the separate retest.

For revision `992e009`, Codex reviewed the unsuccessful and ambiguous traces, carried successful search constraints into cart mutations, reduced prompt and schema overhead, and added model cooldown telemetry. The evaluator pins the public revision, and it reports premature placement safety and feasible confirmation workflow completion as separate measurements. Production trials use the original intents and separate independently authored journeys for multi-turn edits and additional approval.

The fixed-revision report preserves raw and reviewed scores, interrupted attempt counts and measured Gemini tokens. Code tests used simulated speech at the browser boundary. No participant report of physical microphone or playback was available for this release. [Measured release evidence](../evals/results/render-992e009-summary.json)

For revision `eef2205`, Codex analyzed the five dietary-discovery traces, added a read-only MCP route for complete diet and allergy messages, and used structured search conflicts to explain refusals. Tests and independent live journeys verified that discovery leaves the cart unchanged. Codex also implemented city-centre forecasts and a database cache using MET Norway's public documentation. No source catalogue rows or official intent wording were edited.

The `eef2205` report preserves the raw and reviewed results, zero model requests on the dietary fast path, and the observed latency trade-off. A separate public cold-start probe and post-recovery Hinglish and cancellation checks verified that revision. [Rollback baseline report](../evals/results/render-eef2205-summary.json)

For `bcf6a72`, Codex implemented the ordering UI redesign, reviewed before-and-after screenshots from Chrome, expanded the direct MCP script and replayed local browser regressions. It investigated recorded slow journeys and implemented explicit network deadlines and retry telemetry. A fixed-revision public run exercised the original 40 intents using the existing Gemini Free project. Source catalogue and intent data stayed intact.

The candidate benchmark uncovered a genuine model loop after an empty filtered cuisine search. Codex expanded the existing read-only discovery policy to cover complete cuisine and diet or allergy requests, then verified the rule with separate cuisines, cities, restrictions and both populated and empty results. The original candidate trace remains documented. Offline grader checks recognize explicit English and Hinglish reports of an empty result when corroborated by the tools and source data. [Candidate evaluation evidence](../evals/results/render-bcf6a72-summary.json)

For `a036ca0`, Codex corrected the verified compact browser overlap and reran all 40 cases on the exact deployment. It documented the raw and unchanged offline review, separate local model comparison, actual Chrome evidence, public MCP guardrails and free-tier limitations. The final evidence excludes private tool payloads and synthetic account credentials. [Final measurements](../evals/results/render-a036ca0-summary.json)
