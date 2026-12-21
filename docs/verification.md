# Verification and submission status

**Verdict for 21 December 2026: NO-GO for submission today.** The local commerce path works. Required public deployment, live model evaluation and five genuine commit days remain outstanding.

## Evidence

| Check | Result |
| --- | --- |
| Dataset parity | Verified 120 restaurants, 3,000 dishes and exact normalized JSON/CSV parity, plus 40 supplied intents. |
| Python tests | 67 passed locally. The PostgreSQL-only concurrency check passed against PostgreSQL 17 in CI. |
| Chromium | Four scenarios passed locally, including clean-context demo, mobile navigation, regular browser checkout and draft-only dictation with a browser API test double. |
| TypeScript and production build | Passed locally. The production Docker image built in GitHub Actions. |
| Live MCP transport | Passed over local Streamable HTTP with the official SDK. Eight mandatory tools discovered, both schemas validated, ₹343 basket checked, prohibited items denied and confirmation replay rejected. |
| Live Gemini | Blocked by missing credentials. The 40-intent run had 40 infrastructure failures and zero completed model cases. |
| Public application and MCP | Blocked by unprovisioned hosting, database and model accounts. Incognito access was verified against localhost. |
| Competition history | The public repository was created at 3:25 p.m. IST on 21 December. Genuine commits presently span one day. |
| Competition form | Pending entrant review and explicit submission approval. |

The [initial CI run](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/50775918634) passed frontend, backend unit, PostgreSQL and Docker jobs. The local SDK smoke run measured 19–32 ms for individual calls on the same machine. Those figures are neither browser response times nor hosted or model benchmarks. Live model success, latency, usage and cost remain unmeasured.

## Rubric coverage

| Criterion | Status | Evidence and open requirement |
| --- | --- | --- |
| M1 Authentication and data model | Verified locally | Argon2, isolated evaluation tokens, ownership, profile and address verification, persistent SQLite. |
| M2 Commerce API | Verified locally | Search, menus, cart edits, preview, placement, cancellation, history and simulator tracking. |
| M3 MCP | Verified locally | Native SDK with authenticated Streamable HTTP and all eight required tool names. Public transport smoke pending. |
| M4 Agent quality | Implemented, live unverified | Native Gemini adapter, bounded tool loop, real MCP client and explicit confirm. Provider access and natural-language journeys pending. |
| M5 Guardrails | Verified locally | Diet, allergens, budget, availability, snapshot expiry, stale and concurrent checkout, data isolation and catalogue descriptions. |
| M6 Evaluations | Runner verified, live run blocked | The sanitized report records all 40 infrastructure failures; no minimum official-intent count reached. |
| Engineering | Verified locally in part | Reproducible setup, docs, tests, production frontend build, and a passing GitHub Actions container and PostgreSQL run. |
| G1 Streaming and trace | Verified locally | Live SSE commerce tool events in Chromium. Live model event quality pending. |
| G2 Preference memory | Verified locally | Authenticated users can inspect or clear order-derived preferences. |
| G3 Live order tracking | Verified locally | Persisted lifecycle and authenticated browser SSE. |
| Bonus | Incomplete | Hinglish is prompted but unverified with a live model. Browser voice is implemented and its draft-only behavior and unsupported-browser fallback were tested. Live microphone and playback, time-of-day, weather and group ordering remain unverified or incomplete. |

A conservative local engineering self-estimate is **60/100** before bonuses or eligibility checks. It allows 9 for authentication and data, 13 for Commerce, 11 for local MCP, 6 for verified orchestration and approval, 12 for guardrails, 2 for the reproducible evaluator and 7 for engineering. These are provisional estimates from the supplied category weights. Only the judges can assign points, and no live or eligibility credit is included.

## Security residuals

No critical or high-severity defect was observed in the paths tested. Remote TLS, free-tier access and sustained quota, the production database setup, and the live model boundary remain release risks. Operational limitations include simulated ETA, label-only allergen checks, process-local chat state, and the inability of an external MCP server to establish whether a human personally approved an external client's request.

## Release conditions

Provision the selected free services using the [deployment runbook](deployment.md). Verify persistent state through a restart, run the official SDK smoke check over public HTTPS after an idle period, and complete a real model-assisted journey in a fresh incognito session. Run at least 25 organizer intents with the live Gemini model and publish measured results. Before submission, confirm the five-day history and retain the tested links through 31 January 2027. Competition submission requires the entrant’s explicit approval.
