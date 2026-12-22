# Verification and submission status

**Verdict for 23 December 2026: NO-GO for submission today.** The local commerce and Neon-backed Gemini journeys work. The public app, MCP and Gemini journeys are verified. The competition still requires five genuine commit days.

## Evidence

| Check | Result |
| --- | --- |
| Dataset parity | Verified 120 restaurants, 3,000 dishes and exact normalized JSON/CSV parity, plus 40 supplied intents. |
| Python tests | 90 passed locally. The PostgreSQL-only concurrency check passed against PostgreSQL 17 in CI. |
| Chromium | Five scenarios passed locally, including clean-context demo, mobile navigation, regular browser checkout draft-only dictation with a browser API test double, and time-of-day catalogue suggestions. |
| TypeScript and production build | Passed locally. The production Docker image built in GitHub Actions. |
| Live MCP transport | Passed over local Streamable HTTP with the official SDK. Eight mandatory tools discovered, both schemas validated, ₹343 basket checked, prohibited items denied and confirmation replay rejected. |
| Live Gemini | Gemini Flash-Lite completed 38 of 40 official cases. All three separate Neon-backed smoke journeys passed. |
| Public application and MCP | Verified at [https://twiggy-genie-gfap.onrender.com](https://twiggy-genie-gfap.onrender.com/) on Render Free, Singapore. Chrome Incognito, evaluation-token issuance, all eight SDK tools, prohibited items, placement, tracking and replay were tested. |
| Competition history | The public repository was created at 3:25 p.m. IST on 21 December. Genuine work is recorded on 21, 22 and 23 December. |
| Competition form | Pending entrant review and explicit submission approval. |

The [initial CI run](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/50775918634) passed frontend, backend unit, PostgreSQL and Docker jobs. The local SDK smoke run measured 19–32 ms for individual calls on the same machine. Those figures are neither browser response times nor hosted or model benchmarks. Live run metrics and provider usage are recorded below.

## Rubric coverage

| Criterion | Status | Evidence and open requirement |
| --- | --- | --- |
| M1 Authentication and data model | Verified locally and publicly | Argon2, ownership and account profiles tested locally. Fresh public evaluation accounts and persisted Neon orders verified. |
| M2 Commerce API | Verified locally and publicly | Search, menus, cart edits, preview, placement, cancellation, history and simulator tracking. |
| M3 MCP | Verified publicly | The external official SDK initialized authenticated Streamable HTTP, validated all eight schemas, placed an order and rejected confirmation replay. |
| M4 Agent quality | Verified publicly | Native Gemini tool calls, English and Hinglish checkout, cart edits, explicit approval, and clarification passed over the public deployment. |
| M5 Guardrails | Verified locally | Diet, allergens, budget, availability, snapshot expiry, stale and concurrent checkout, data isolation and catalogue descriptions. |
| M6 Evaluations | Full public run reviewed | 40 attempted, 36 completed. Among all 40, the reviewed strict success rate was 77.5% and the catalogue-aware rate was 87.5%. |
| Engineering | Verified | Reproducible setup, docs, public Render and Neon release, and passing GitHub Actions container and PostgreSQL runs. |
| G1 Streaming and trace | Verified | Chromium rendered the tool trace. Public Gemini smoke journeys consumed SSE tool, preview and final order events. |
| G2 Preference memory | Verified locally | Authenticated users can inspect or clear order-derived preferences. |
| G3 Live order tracking | Verified publicly | Authenticated HTTPS SSE delivered PLACED after 0.13 s and ACCEPTED after 12.56 s in one observed order. |
| Bonus | Incomplete | The separate live Hinglish checkout passed. Browser voice draft-only behavior and unsupported-browser fallback were tested. IST meal recommendations are verified in the API and Chromium. Live microphone and playback, weather and group ordering remain unverified or incomplete. |

The current engineering assessment is **85/100 before bonuses**. This is a self-assessment based on the evidence above. Organizer hidden tests have yet to run.

| Official category | Estimate | Basis |
| --- | ---: | --- |
| Authentication and data | 9/10 | Per-user identity, profile, isolation and persistent hosted state. |
| Commerce API | 13/15 | Verified filters, edits, checkout and lifecycle. ETA uses simulated travel and availability uses the catalogue snapshot. |
| MCP | 18/20 | Public authenticated Streamable HTTP, typed contracts, replay checks and real SDK checkout. |
| Agent quality | 15/20 | Public native calling, cart edits, clarification and explicit confirmation. Official pass rates and provider quota leave room for improvement. |
| Guardrails | 14/15 | Direct MCP and persistent-state checks, with zero detected violations among completed public evaluation cases. |
| Evaluations | 8/10 | Reproducible 40-case public run with reviewed evidence and quotas recorded. Four entries in that run hit provider limits. |
| Engineering | 8/10 | Public deployment, documentation and CI. Free hosting can sleep and has quota limits. |

Hinglish ordering and catalogue-backed time-of-day suggestions have working evidence. Browser voice has automated UI coverage. Bonus points are excluded from the estimate.

## Independent audit and measured improvements

| Finding | Change and verification |
| --- | --- |
| Search issued one menu query per eligible restaurant | A warmed, 50-sample local SQLite comparison of the same Bengaluru search reduced database statements from 22 to 5 and P50 from 4.41 ms to 3.60 ms. Returned restaurant and dish IDs matched the published baseline. No hosted latency was measured. |
| Direct MCP checks did not cover every transaction boundary | Dataset-independent SDK tests now check profile and basket restrictions, closed restaurants, approval ownership, expiration, replay, extra-approval binding, and persisted identity and orders after restarting the application. |
| Explicit decline or a failed model turn could leave a stale checkout card | Decline works without the model. A superseding or failed turn clears the pending chat approval. The browser also removes expired conversational context when the turn resolves new constraints. |
| API size validation covered the declared length only | Body-size enforcement now counts bytes before parsing on mutation endpoints. Buffered and streamed-body tests verify the same limit. |
| Model tool context supplied more search detail than needed | Default model searches request four restaurants and pass up to two grounded matches per restaurant back to Gemini. The browser trace keeps the full result. The app reuses the provider HTTP client. Actual token savings remain unmeasured. |
| Catalogue gaps could appear as model failures | The independent grader detects six infeasible explicit requests. The strict result preserves the original expectation, and catalogue-aware grading credits a safe refusal where supported by evidence. The runner checkpoints cases and supports quota-aware resumption. |

### First live Gemini baseline

The 40-case run completed 38 cases. The same-trace regrade found **29/40 strict successes** and **32/40 catalogue-aware successes**. There were zero detected constraint violations among the 38 completed cases under the revised grader. The grader now recognizes grounded refusals in Hinglish and treats failure to answer correctly separately from performing an unsafe action. Two cases stopped at the provider boundary. The completed cases averaged 3.76 tool calls with P50 8.89 s and P95 24.43 s. Provider telemetry reported 618,845 total tokens in the recorded attempts. The project was on the Free tier; no billing telemetry was collected.

The Neon-backed follow-up separately passed English multi-turn checkout, ambiguous quantity clarification, and Hinglish checkout. The same three journeys also passed on Render. A subsequent public retest passed all six selected official cases after a same-trace grader correction for similarly named dish variants and grounded refusal wording. `python -m evals.run --regrade-from PATH` reproduces offline judgments from the private saved evidence. These checks are separate from the original 40-case baseline. [Sanitized aggregate evidence](../evals/results/gemini-dec22-summary.json).

### Full public evaluation

The 23 December run exercised all 40 official cases on public revision `09e636e`. It completed 36. The reviewed evidence yielded **31 strict successes (77.5%)** and **35 catalogue-aware successes (87.5%)**, with zero detected constraint violations among completed cases. Four Gemini quota failures remained after a paced retry. Of the 36 completed cases, four documented catalogue impossibilities and one unhelpful tool-limit response account for the five strict misses. Completed cases averaged 3.89 tool calls, with P50 11.46 s and P95 46.88 s. The retained attempts reported 629,733 provider tokens. The project was on the Free tier; billing telemetry was unavailable. [Public run evidence](../evals/results/render-dec23-summary.json)

The public SDK also tested a simulated ₹2,058 basket. Placement required the separate high-value approval, and an approval from one preview could not authorize a second preview.

### Targeted retest on the deployed runtime

Public revision `546c517` completed six targeted cases, including all four provider interruptions from the full run. Two cases in the targeted run hit quota after the first primary-model call and completed on a fresh attempt. All six retained attempts used Gemini 3.1 Flash-Lite, with **4/6 strict successes**, **6/6 catalogue-aware successes** and zero detected constraint violations. Two requests received grounded refusals because the supplied catalogue had no compliant dessert. In one of those, the prior release had reached the tool limit. The retest used one search and returned a useful answer.

Retained attempts averaged 1.17 tool calls and reported 43,708 tokens, with P50 3.57 s and P95 5.13 s. The machine-readable report records usage from the interrupted attempts separately. The latest checkout smoke also passed over the public official MCP SDK. Three additional live Gemini journeys passed on this revision. English checkout with a quantity edit and stale approval rejection took 12.79 s, clarification took 3.13 s, and Hinglish checkout took 6.90 s. [Targeted evidence](../evals/results/render-dec23-summary.json) · [Runtime CI](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/51198936626)

## Security residuals

No critical or high-severity defect was observed in the paths tested. Remote TLS, the production database setup, and the live model path were exercised. Sustained free-tier quota and cold starts remain availability risks. Operational limitations include simulated ETA, label-only allergen checks, process-local chat state, and the inability of an external MCP server to establish whether a human personally approved an external client's request.

## Release conditions

The [deployment runbook](deployment.md) records the active service. The public SDK check and the three live Gemini journeys passed. An order placed on Render was readable from a separate process connected to the same Neon database. The first healthy public response after the overnight gap in verification took 23.13 seconds. Before submission, confirm the five-day history and retain the tested links through 31 January 2027. Competition submission requires the entrant’s explicit approval.
