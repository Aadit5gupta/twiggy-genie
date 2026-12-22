# AI usage log

| Tool | Work assisted |
| --- | --- |
| OpenAI Codex and its parallel AI agents | Planned module boundaries, built the backend and React interface, wrote tests and the evaluator, audited the dataset, researched hosting, and drafted implementation and walkthrough documentation. |
| OpenAI ImageGen | Generated the original food photograph on the welcome panel. |
| Gemini API integration | Implements Genie's native function-calling role. No live API call was verified during this run because an API key was unavailable. Unit tests used a mocked model response with a genuine MCP client. |

The organizer catalogue, stated requirements and submission-page conditions came from the entrant. None of the source catalogue rows or evaluation requests were authored or changed by AI. AI-assisted code includes the relational schema, REST endpoints, constraints, transaction policy, MCP adapter, model orchestration, evaluator and UI. This project does not claim human authorship for those components.

Engineering decisions included sharing one service between REST and MCP, using deterministic guardrails for commerce facts, using versioned checkout previews, and keeping placement and cancellation outside the model's tool list. The public repository omits the original dataset while preserving its identifiers on import.

Codex used the actual dataset audit, automated tests, official SDK smoke client and browser evidence where recorded. The 40-intent run recorded provider unavailability. The live model, hosted application, and public MCP verification need their own measured results.

The entrant supplied requirements and corrected the submission deadline. Independent human code review and any subsequent human edits should be appended here as they happen.

In the follow-up audit, Codex added direct MCP contract regressions and API-body tests, improved approval state handling, batched catalogue reads, and built account preflight, journey smoke, and resumable evaluation tooling. It also implemented current-meal suggestions from real catalogue rows. Verification includes local SQLite benchmarks and Chromium checks. Provider terms and free-tier setup were checked against official documentation. No live Gemini success or public deployment was recorded.

The 23 December work used real Gemini outputs to identify catalogue-grounding issues, added reproducible offline review, verified public MCP, order event streaming, cold wake-up and high-value approval, and added bounded provider quota recovery. The official public report preserves completed-case metrics and provider failures.

The public quota retest confirmed native tool calling on Gemini 3.1 Flash-Lite. Reviewing the saved replies exposed two grading gaps. The evaluator now recognizes explicit empty-search wording and verifies profile-grounded allergy refusals against the requested allergen. The public report preserves both the full run and the separate retest.
