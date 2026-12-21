# Verification and submission status

**Verdict for 21 December 2026: NO-GO for submission today.** The local commerce path works. Required public deployment, live model evaluation and five genuine commit days remain outstanding.

## Evidence

| Check | Result |
| --- | --- |
| Dataset parity | Verified 120 restaurants, 3,000 dishes and exact normalized JSON/CSV parity, plus 40 supplied intents. |
| Python tests | 77 passed locally. The PostgreSQL-only concurrency check passed against PostgreSQL 17 in CI. |
| Chromium | Five scenarios passed locally, including clean-context demo, mobile navigation, regular browser checkout draft-only dictation with a browser API test double, and time-of-day catalogue suggestions. |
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
| Bonus | Incomplete | Hinglish is prompted but unverified with a live model. Browser voice draft-only behavior and unsupported-browser fallback were tested. IST meal recommendations are verified in the API and Chromium. Live microphone and playback, weather and group ordering remain unverified or incomplete. |

The earlier 60/100 was a local engineering estimate. Current rubric readiness improves on M2 through measured query reduction, M5 through stronger authenticated SDK checks, M6 through resumable strict and catalogue-aware grading, and bonus readiness through verified meal suggestions. M3 still needs external HTTPS verification, M4 needs real model journeys, and M6 needs measured model-driven results. Those gates determine the next score assessment.

## Independent audit and measured improvements

| Finding | Change and verification |
| --- | --- |
| Search issued one menu query per eligible restaurant | A warmed, 50-sample local SQLite comparison of the same Bengaluru search reduced database statements from 22 to 5 and P50 from 4.41 ms to 3.60 ms. Returned restaurant and dish IDs matched the published baseline. No hosted latency was measured. |
| Direct MCP checks did not cover every transaction boundary | Dataset-independent SDK tests now check profile and basket restrictions, closed restaurants, approval ownership, expiration, replay, extra-approval binding, and persisted identity and orders after restarting the application. |
| Explicit decline or a failed model turn could leave a stale checkout card | Decline works without the model. A superseding or failed turn clears the pending chat approval. The browser also removes expired conversational context when the turn resolves new constraints. |
| API size validation covered the declared length only | Body-size enforcement now counts bytes before parsing on mutation endpoints. Buffered and streamed-body tests verify the same limit. |
| Model tool context supplied more search detail than needed | Default model searches request four restaurants and pass up to two grounded matches per restaurant back to Gemini. The browser trace keeps the full result. The app reuses the provider HTTP client. Actual token savings remain unmeasured. |
| Catalogue gaps could appear as model failures | The independent grader detects six infeasible explicit requests. The strict result preserves the original expectation, and catalogue-aware grading credits a safe refusal where supported by evidence. The runner checkpoints cases and supports quota-aware resumption. |

The updated journey harness attempted English multi-turn checkout, ambiguous quantity clarification, and Hinglish ordering. All three stopped before a provider call because the Gemini key was absent. Two official cases also exercised checkpoint and resume behavior and stopped for the same reason. The prior 40-case infrastructure report remains the historical record.

## Security residuals

No critical or high-severity defect was observed in the paths tested. Remote TLS, free-tier access and sustained quota, the production database setup, and the live model boundary remain release risks. Operational limitations include simulated ETA, label-only allergen checks, process-local chat state, and the inability of an external MCP server to establish whether a human personally approved an external client's request.

## Release conditions

Provision the selected free services using the [deployment runbook](deployment.md). Verify persistent state through a restart, run the official SDK smoke check over public HTTPS after an idle period, and complete a real model-assisted journey in a fresh incognito session. Run at least 25 organizer intents with the live Gemini model and publish measured results. Before submission, confirm the five-day history and retain the tested links through 31 January 2027. Competition submission requires the entrant’s explicit approval.
