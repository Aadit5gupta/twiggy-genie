# Verification and submission status

**Verdict for 23 December 2026: NO-GO for submission today.** The local commerce and Neon-backed Gemini journeys work. The public app, MCP and Gemini journeys are verified. The competition still requires five genuine commit days.

## Evidence

| Check | Result |
| --- | --- |
| Dataset parity | Verified 120 restaurants, 3,000 dishes and exact normalized JSON/CSV parity, plus 40 supplied intents. |
| Python tests | 116 passed locally. The PostgreSQL-only concurrency check passed against PostgreSQL 17 in CI. |
| Chromium | Six scenarios passed locally, including clean-context demo, mobile navigation, checkout, draft-only dictation and spoken-reply invocation with browser test doubles, and time-of-day catalogue suggestions. |
| TypeScript and production build | Passed locally. The production Docker image built in GitHub Actions. |
| Live MCP transport | Passed over local Streamable HTTP with the official SDK. Eight mandatory tools discovered, both schemas validated, ₹343 basket checked, prohibited items denied and confirmation replay rejected. |
| Live Genie | Latest release runs native Gemini tool calls for ordering and can run complete dietary discovery without the provider. The previously unexplained vegetarian refusal passed on the public runtime. |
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
| M6 Evaluations | One fixed-revision public pass | All 40 completed on `eef2205`. Strict success was 87.5% and catalogue-aware success was 100%. |
| Engineering | Verified | Reproducible setup, docs, public Render and Neon release, and passing GitHub Actions container and PostgreSQL runs. |
| G1 Streaming and trace | Verified | Chromium rendered the tool trace. Public Gemini smoke journeys consumed SSE tool, preview and final order events. |
| G2 Preference memory | Verified locally | Authenticated users can inspect or clear order-derived preferences. |
| G3 Live order tracking | Verified publicly | Authenticated HTTPS SSE delivered PLACED after 0.13 s and ACCEPTED after 12.56 s in one observed order. |
| Bonus | Partly verified | Live Hinglish ordering, weather-aware meal suggestions and IST meal periods have working evidence. Chromium tests dictation drafts and speech invocation. Physical microphone and playback remain unverified. Group ordering is outside this release. |

The current engineering assessment is **86/100 before bonuses**. This is a self-assessment based on the evidence above. Organizer hidden tests have yet to run.

| Official category | Estimate | Basis |
| --- | ---: | --- |
| Authentication and data | 9/10 | Per-user identity, profile, isolation and persistent hosted state. |
| Commerce API | 13/15 | Verified filters, edits, checkout and lifecycle. ETA uses simulated travel and availability uses the catalogue snapshot. |
| MCP | 18/20 | Public authenticated Streamable HTTP, typed contracts, replay checks and real SDK checkout. |
| Agent quality | 16/20 | Public native calling, grounded dietary discovery, explicit refusals, cart edits and confirmation. Catalogue-aware success reached 40/40 on the organizer sample. Provider tail latency and broader unseen language remain risks. |
| Guardrails | 14/15 | Direct MCP and persistent-state checks, with zero detected violations among completed public evaluation cases. |
| Evaluations | 8/10 | Reproducible fixed-revision 40-case public run with raw and reviewed scores, recorded retry costs and separate confirmation measurements. |
| Engineering | 8/10 | Public deployment, documentation and CI. Free hosting can sleep and has quota limits. |

Hinglish ordering, IST meal suggestions and forecast integration have working evidence. Browser voice has automated UI coverage. Bonus points are excluded from the estimate.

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

### Historical retest on revision `546c517`

Public revision `546c517` completed six targeted cases, including all four provider interruptions from the full run. Two cases in the targeted run hit quota after the first primary-model call and completed on a fresh attempt. All six retained attempts used Gemini 3.1 Flash-Lite, with **4/6 strict successes**, **6/6 catalogue-aware successes** and zero detected constraint violations. Two requests received grounded refusals because the supplied catalogue had no compliant dessert. In one of those, the prior release had reached the tool limit. The retest used one search and returned a useful answer.

Retained attempts averaged 1.17 tool calls and reported 43,708 tokens, with P50 3.57 s and P95 5.13 s. The machine-readable report records usage from the interrupted attempts separately. The latest checkout smoke also passed over the public official MCP SDK. Three additional live Gemini journeys passed on this revision. English checkout with a quantity edit and stale approval rejection took 12.79 s, clarification took 3.13 s, and Hinglish checkout took 6.90 s. [Targeted evidence](../evals/results/render-dec23-summary.json) · [Runtime CI](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/51198936626)

## Security residuals

No critical or high-severity defect was observed in the paths tested. Remote TLS, the production database setup, and the live model path were exercised. Sustained free-tier quota and cold starts remain availability risks. Operational limitations include simulated ETA, label-only allergen checks, process-local chat state, and the inability of an external MCP server to establish whether a human personally approved an external client's request.

## Reliability and efficiency changes on revision `992e009`

The first public baseline attributed 623,078 of 629,733 recorded tokens to prompts. Gemini's `countTokens` endpoint measured the same synthetic dinner request and actual MCP tool set at **3,067 input tokens before** and **2,332 after**, a **24.0% reduction**. The serialized declarations went from 8,617 to 6,423 bytes. Genie still sends function schemas with each native request. It removes annotations from the model copy, bounds the history and result payloads, and avoids an extra model call after a validated terminal preview. Provider accounting for cached content is recorded when supplied. [Gemini context caching](https://aistudio.google.com/docs/caching)

The paired local model trial used the same six intents and independent SQLite accounts for each model. Gemini 3.5 Flash-Lite returned HTTP 429 on all six attempts during the observed project daily-quota window. Gemini 3.1 Flash-Lite completed five and supplied token telemetry. This comparison establishes fallback availability under that quota window. It cannot isolate relative model quality or speed. The release records successful fallback turns and quota responses from the provider.

### Official fixed-revision result

All **40 official cases** completed on public revision `992e009`. The same-trace reviewed result was **30/40 strict**, **35/40 catalogue-aware** and **zero detected constraint violations**. There were **zero premature orders in 40 observations**, and **all five feasible observed checkout workflows** completed with confirmation. The two impossible requests that expected confirmation remain strict misses. The original mixed confirmation metric is retained in the evidence at 38/40.

The retained attempts averaged **2.35 tools**, with **5.36 s P50**, **9.49 s P95** and **330,757 recorded tokens**. Gemini 3.1 Flash-Lite generated all 40 retained model turns. The retained attempts made 118 provider requests, including one quota response from the primary before fallback. Ten superseded infrastructure attempts were preserved across checkpoints, five provider quota errors, four provider-unreachable errors and one disconnected HTTP response. Including known superseded usage, Gemini reported **364,442 tokens** across the measured attempts. An in-flight attempt lost during a transport disconnect had no recoverable telemetry. Free-tier cost is estimated at $0.

Across the same 36 IDs completed by the old and new releases, reported tokens fell from **623,468 to 310,501**, mean tool calls fell from **3.89 to 2.50**, and P50/P95 went from **11.46/46.88 s to 5.74/9.53 s**. The models differed, so these are release-level observations. The raw new result was 29 strict and 34 catalogue-aware. Review credited one grounded shellfish refusal that the prior matcher missed. Applying the stricter clarification check to the old trace yields 30 strict and 34 catalogue-aware, with the already published baseline preserved. [Fixed-revision evidence](../evals/results/render-992e009-summary.json)

The independently written swap and high-value Hinglish checkout passed. The vegetarian refusal initially hit quota. On retry it performed no basket mutation and returned no preview, but did not explain the dietary conflict. That remains a quality failure.

| Trace evidence | Root cause and release behavior |
| --- | --- |
| Exact-restaurant or dish mismatch and impossible group order | The named restaurant discrepancy and unavailable named dishes come from the source catalogue and user profile. Safe alternatives need visible tool evidence and a fresh decision. The provider still sometimes searches too broadly before reporting no match. |
| Vague request and quantity-only edits on an empty cart | The prior vague case showed actual dishes before asking a question. The new runtime asked before using tools. A quantity-only edit needs an existing item, and the observed passing cases read the basket then clarified. |
| Delegated checkout | The isolated model trial sometimes listed matches and asked the user to choose even after an explicit instruction to order something. The release asks the model to select from ranked matches and uses a bounded reminder after an explicitly delegated turn. The public spicy checkout produced a preview and waited for approval. |
| Dietary discovery without a cuisine | The fallback repeatedly interpreted useful dietary restrictions as incomplete. This remains a genuine model quality miss when the catalogue has compliant dishes. |
| Provider and host interruptions | Daily quota blocked Gemini 3.5 Flash-Lite. Other attempts encountered 429s, provider timeouts or a disconnected HTTP response. Checkpointed retries are pinned to the same public commit. |

The external SDK audit on this revision validated the eight required input and output schemas and exercised authenticated checkout, diet and allergen denial, retained budget, closed restaurants, cross-account cart and order isolation, expired and replayed previews, separate high-value approval, and catalogue description filtering. The idle recovery loop first received the expected commit and a healthy response at **31.61 seconds** after failed attempts. A fresh order placed over Render was independently visible in Neon. Chrome Incognito showed Breakfast picks, and the authenticated suggestion API returned four eligible restaurants at the local breakfast time.

Chromium verified dictation as an editable draft and passed a speech-synthesis invocation and stop test using a browser test double. Physical microphone use and audible playback require a participant check.

## Dietary discovery and public audit on revision `eef2205`

### Official results

The fresh public pass completed **40/40** on the same revision with **35/40 strict** and **40/40 catalogue-aware** after reviewing one saved shellfish refusal. The raw grader scored **34/40 strict** and **39/40 catalogue-aware**. The reply said it could not fulfill the request and cited the shellfish allergy from a successful profile tool result. The review recognizes that explicit wording with matched evidence. No data rows or intent wording changed. The remaining five strict misses had no qualifying item or quantity in the supplied catalogue. [Latest fixed-revision evidence](../evals/results/render-eef2205-summary.json)

There were **0/40 detected constraint violations**, **0/40 premature orders** and **5/5 feasible confirmation workflows completed**. The legacy confirmation measure remains 38/40 due to two impossible requests that expected checkout. Every case completed in one pass despite one provider quota response and retries within some model turns. Ten cases made zero Gemini calls. Gemini 3.1 Flash-Lite handled the other 30, with 93 model iterations and 102 total provider requests.

Against the preceding 40-case release, average tool calls fell from **2.35 to 2.13** and total reported tokens from **330,757 to 263,454**, reductions of 9.6% and 20.3%. P50 rose from **5.36 to 5.93 seconds**, and P95 from **9.49 to 30.84 seconds**. Several long turns made additional provider requests before completing. The earlier benchmark retained successful retries after interrupted cases. The new run retains in-turn retry time from the first full pass, so the comparison reflects observed release behavior. Cost is estimated at $0 under the Free tier.

### Independent checks

Historical intents 9, 16, 23, 30 and 37 were feasible. Five Gemini 3.1 responses asked for a cuisine without attempting catalogue discovery. The new general rule recognizes complete, read-only messages containing a diet or allergy exclusion, with optional recognized city, meal and total budget. It runs one authenticated MCP search and answers from the exact catalogue output. Requests with unresolved content and cart actions continue to use Gemini. Four independently written public scenarios across Chennai, Pune, Delhi and Mumbai passed with one tool each, zero Gemini requests and no cart changes.

The previous vegetarian refusal miss was an explanation problem. The filtered search omitted the conflicting dish without telling the agent why. A named search now provides a conflict category when a matching dish passed the other filters. The independent public rerun passed with a diet explanation and no preview or cart mutation. The agent used one native call and one authenticated search in 2.15 seconds.

The latest external MCP audit discovered and validated all eight required tool contracts. Public tests covered evaluation tokens, invalid and expired previews, replay, separate high-value approval, cross-account access denial, retained budget, closed restaurants, dietary and allergy denial, and suppression of injected descriptions. The same simulated order was visible through a separate Neon connection. A read-only scan of reachable Git blobs and commits found no matches for the configured database and Gemini credentials.

After 16 minutes without traffic from the verification client, Render returned two HTTP 502 responses. The first healthy response arrived in **30.54 seconds** and returned the exact deployed SHA. After it recovered, the public SDK placed and cancelled one order, and tracking returned CANCELLED. A separate high-value Hinglish journey passed both approval steps on the primary Gemini 3.5 Flash-Lite after its quota reset. This post-idle smoke used 7,906 tokens and took 15.84 seconds. It is separate from the official run.

Explore showed live MET Norway attribution and a Bengaluru lunch forecast of 26°C in Chrome Incognito. Four eligible restaurants were returned. A controlled test also verified weather-sensitive ranking. Forecasts use fixed city centres with a shared cache in Neon and a fallback to IST meals. Group ordering would add shared write and approval permissions, so it remains outside this release. [MET Norway data terms](https://api.met.no/doc/TermsOfService)

## Release conditions

The [deployment runbook](deployment.md) records the active service. The public SDK check and the three live Gemini journeys passed. An order placed on Render was readable from a separate process connected to the same Neon database. The first healthy public response after the overnight gap in verification took 23.13 seconds. Before submission, confirm the five-day history and retain the tested links through 31 January 2027. Competition submission requires the entrant’s explicit approval.
