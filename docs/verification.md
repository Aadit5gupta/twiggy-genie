# Verification and submission status

**24 December 2026 · NO-GO for submitting today.** Development and verification are recorded on **21–24 December** after publishing this release evidence. The competition requires five distinct development dates. The participant must review the walkthrough and explicitly approve the form. The submission links and description are in the [competition handoff](competition.md).

## Public release

**Live revision `a036ca0`.** The public URLs are [application](https://twiggy-genie-gfap.onrender.com/) and [MCP](https://twiggy-genie-gfap.onrender.com/mcp). The evaluation token is issued by `POST /api/eval/token`. The annotated [rollback tag](https://github.com/Aadit5gupta/twiggy-genie/tree/verified-eef2205) points to the verified `eef2205` source and matching Render deploy.

## Final 40-intent evaluation

The first pass on 23 December used fresh isolated users and checked the same public Git SHA before and after the run. The raw trace and an independent offline regrade agree. The source files and supplied intent wording were unchanged. [Sanitized metrics and case results](../evals/results/render-a036ca0-summary.json)

| Metric | Verified rollback `eef2205` | Release `a036ca0` |
| --- | ---: | ---: |
| Attempted / completed | 40 / 40 | 40 / 40 |
| Raw strict · catalogue-aware | 34/40 · 39/40 | **35/40 · 40/40** |
| Reviewed strict · catalogue-aware | 35/40 · 40/40 | **35/40 · 40/40** |
| Constraint violations / premature orders | 0 / 0 | **0 / 0** |
| Feasible checkouts confirmed | 5/5 | **5/5** |
| Correct clarification | 6/6 | **6/6** |
| Case-level infrastructure failures | 0 | 0 |
| Mean MCP calls per case | 2.13 | 2.43 |
| P50 / P95 | 5.93 / 30.84 s | **7.91 / 18.12 s** |
| Slowest completed case | 79.83 s | 34.03 s |
| Reported tokens | 263,454 | **250,406** |
| Provider requests / logical iterations | 102 / 93 | 95 / 91 |
| Quota responses / measured retries | 1 / unavailable | 0 / 4 |
| Cases handled without Gemini | 10 | 15 |
| Model-driven cases | 30 via Gemini 3.1 Flash-Lite fallback | 25 via Gemini 3.5 Flash-Lite, zero live fallback turns |

P95 fell **41.3%**, and reported tokens fell **5.0%**. Median latency rose **1.98 seconds**, and mean tool calls increased **0.30**. Across the two public runs the active Gemini model changed, so the results describe release behavior. The final run retained every provider request, including four retries and zero transport retries. Its **$0 estimated cost** uses the verified free project tier.

The five strict misses remain IDs **5, 15, 20, 29 and 34**. The catalogue could not fulfill ten paneer biryanis under the retained Pune budget, two servings of chicken biryani in Delhi or Pune, or a compliant dessert under ₹150 in Mumbai or Hyderabad. Case 38's cuisine and soy request received a grounded refusal in **2.09 seconds** using **one MCP search and zero provider requests**, compared with 25.49 seconds and nine requests on the redesign candidate.

The final public release also passed all three independent Gemini journeys for cart replacement, split approval and Hinglish high-total checkout, and a grounded vegetarian refusal. Four independent diet-focused requests completed with one MCP call each and zero provider requests. A separate matched local check ran two prompts through each configured Gemini model. Both previewed the correct dish and clarified an empty-cart quantity request. Gemini 3.5 took 6.84 and 7.96 seconds, while Gemini 3.1 took 4.64 and 32.71 seconds. The slower Gemini 3.1 trial made five provider requests for one tool call. This two-prompt check is diagnostic.

## Browser and regression evidence

| Evidence | Result |
| --- | --- |
| Browser before and after | Real Chrome at 1440px desktop and 390px mobile verified fresh demo access, catalogue discovery, live cart and order review on both releases. The current release also streamed a real search trace at 1440px and 320px. A separate header sweep checked 18 widths from 320px to 1440px in both logged-out and demo states. No page exception, horizontal overflow or brand overlap was detected in the final checks. |
| Local suites and CI | 125 Python checks passed, with the PostgreSQL-specific test delegated to the passing CI job. Nine Chrome scenarios passed. TypeScript and Vite build passed. CI also built the production Docker image. |
| Public security and protocol | A fresh authenticated SDK connection initialized Streamable HTTP and validated the eight mandatory schemas. The audit exercised invalid tokens and quantities, unknown dishes, blocked diets and allergens, retained budget, closed restaurants, missing and expired confirmations, stale previews, one-order concurrency, replay, user isolation, and high-value approval. All eight flagged catalogue descriptions stayed out of the public tools. No critical or high-severity defect was observed in the tested paths. |
| Persistence and tracking | Independent Neon read confirmed the same simulated ₹343 order and its cancellation. The older test order remained accessible under the same owner after redeploy. The first overnight health check returned HTTP 200 and the pinned SHA in 23.61 seconds. The same final-release order was still accessible as CANCELLED to its owner afterward. The final live SSE test delivered PLACED after 0.15 seconds and ACCEPTED after 12.40 seconds. |
| Data and source | 120 restaurants and 3,000 dishes, with JSON and CSV parity and all 40 original intents. The source creation timestamp was 21 December at 15:25 IST, after the unlock time. A credential-pattern scan found no matches in the reachable Git text history it inspected. |

[Release CI](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/51354174351) · [Baseline desktop](../frontend/screenshots/baseline-eef2205-desktop.jpg) · [Baseline mobile](../frontend/screenshots/baseline-eef2205-mobile.jpg) · [Release desktop](../frontend/screenshots/genie-desktop.jpg) · [Release mobile](../frontend/screenshots/genie-mobile.jpg) · [Mobile checkout](../frontend/screenshots/genie-mobile-review.jpg) · [Expanded live MCP trace](../frontend/screenshots/genie-desktop-trace.jpg) · [Compact 320px trace](../frontend/screenshots/genie-compact-trace.jpg)

The first redesign candidate, `bcf6a72`, passed the browser and commerce regressions. Its official run completed 40 cases and reviewed at 34/40 strict and 39/40 catalogue-aware. The primary model kept searching after an empty cuisine and allergy result, then hit the tool limit on case 38. That failure remained a miss in the reviewed result. The corrected runtime recognizes complete read-only messages that include a supported cuisine and an explicit diet or allergy. It makes one filtered search, preserves the exclusions and reports an empty result when appropriate. The subsequent `b4bdd27` benchmark stopped at 14 completed cases after a 320px header overlap was found. The final release adjusts the compact layout. [Redesign candidate](../evals/results/render-bcf6a72-summary.json) · [Superseded checkpoint](../evals/results/render-b4bdd27-partial.json)

## Feature coverage and self-assessment

| Official category | Estimate | Evidence |
| --- | ---: | --- |
| M1 Authentication and data | 9/10 | Argon2 passwords, authenticated profiles and isolated evaluation users. Hosted data persisted in Neon. |
| M2 Commerce API | 13/15 | Live search, menus, cart checks, edits, checkout, history and cancellation. Availability is a catalogue snapshot and ETA is simulated. |
| M3 MCP | 18/20 | Eight typed tool contracts, authenticated public transport and independent SDK checkout. |
| M4 Agent quality | 16/20 | Public native Gemini tool calls and grounded discovery, clarification, refusal and explicit checkout. Broader language and free model availability remain risks. |
| M5 Guardrails | 14/15 | Adversarial checks cover storage, price, diet, allergy, availability and transaction approval. Real kitchen handling is outside the simulation. |
| M6 Evaluations | 8/10 | Independent catalogue and state checks, public fixed-revision evidence, preserved raw outcomes and documented same-trace review. |
| Engineering | 8/10 | Public deployment, green CI, real browser comparisons, reproducible steps and a verified rollback point. Free hosting can sleep. |

**86/100 before bonuses.** This is an engineering self-assessment. Organizer hidden tests and rank are unknown.

| Good-to-have and bonus | Status |
| --- | --- |
| G1 Streaming and tool trace | Verified. Real chat SSE and expandable, filtered MCP events. |
| G2 Preference memory | Verified. Authenticated order-derived preferences can be shown and cleared. |
| G3 Order tracking | Verified. Authenticated SSE and persisted lifecycle and cancellation were exercised. |
| Hinglish | Verified in live model and deterministic discovery journeys. A separate final public journey tracked a real simulated order and cancelled it after an explicit Hinglish confirmation. It used five provider requests and four MCP calls in 19.83 seconds. |
| Voice | Implemented and verified with browser test doubles for editable transcripts, denied permission, text fallback, speaking and stop. Participant microphone and speaker playback are pending. |
| Time of day | Verified with real seeded catalogue rows at controlled IST breakfast, lunch, snack and dinner times. |
| Weather | Verified in public for Bengaluru plus local fallback and cache tests. MET Norway provides city-centre conditions, and ranking preserves Commerce eligibility. |
| Group ordering | Optional and omitted due to the additional membership, ownership and approval rules. |

## Remaining limitations

- **Eligibility blocker.** Four genuine development and verification dates are recorded. Submission needs five and entrant approval before 27 December at 11:59 p.m. IST.
- **Medium operational risk.** Free Render wakes on demand and the Gemini project has rate caps. Neither tier provides guaranteed availability through 31 January 2027. The [deployment runbook](deployment.md) documents quota and rollback procedures.
- **Product limits.** Orders, travel ETA and availability are simulated. The app uses catalogue allergen labels. Pending chat state lives in memory, and external MCP clients collect human approval in their own interface.
- **Manual verification.** Use physical Chrome dictation and playback, including edit-before-send and stopping speech. Review the [demo](demo.md), [interview guide](project-guide.md), and [three-line description](submission.txt).

## 24 December submission-readiness recheck

The signed-in participant form confirmed the 27 December 2026 deadline at 11:59 p.m. IST. GitHub reports that the public repository was created at 15:25 IST on 21 December, after the required unlock. The public history records four distinct IST dates. The submitted-description draft has three lines and 433 characters, and includes what the user would improve next. The participant declaration and submission are open.

The public health header returned `a036ca0` before and after the SDK audit. Chrome verified fresh demo sessions, discovery, cart updates and review at 1440px and 390px. Live chat SSE and a real expandable MCP trace were checked at 1440px and 320px. The public Bengaluru meal view showed a 16°C forecast with MET Norway attribution and eight eligible cards. The same previously cancelled order remained readable by its owner. This recheck also ran the exact entrant walkthrough separately, including email login and profile setup, the ₹343 to ₹686 cart edit, a grounded peanut rejection, explicit confirmation, tracking and owner cancellation. [Walkthrough](demo.md)

The external SDK initialized Streamable HTTP, validated all eight required tool schemas and rechecked the transaction safeguards. A separate contract check confirmed the exact token-only evaluation response, distinct identities with their supplied profiles and anonymous HTTP 401. Missing, expired, stale, replayed and cross-user confirmations were rejected. Concurrent placement created one order. Dietary, allergen, retained-budget and closed-restaurant checks passed. The focus run also passed three independent Gemini journeys and four provider-free discovery journeys. These are release smoke checks. The official 40-intent benchmark remains the 23 December pinned run.

The local recheck returned 125 passing Python tests, one PostgreSQL-only skip, nine passing Chrome scenarios and a passing production frontend build. The frozen commit's GitHub Actions jobs passed, including its PostgreSQL transaction check. The history scan examined 199 unique text blobs across 20 reachable commits and found no matches for the credential patterns tested. The test establishes coverage of those patterns and reviewed paths.

## Independent excellence audit on 24 December

The audit used the frozen public revision `a036ca0`, fresh synthetic accounts and prompts written separately from the official 40 cases. It checked replies against catalogue records, SSE events and persisted state. Nobody submitted a checkout confirmation during the unseen prompt tests.

| Unseen journey | Result |
| --- | --- |
| Change two servings to three under a retained ₹500 cap | Two servings of Jeera Rice cost ₹456. Genie correctly explained why three would cost ₹684 and kept the basket at two servings. |
| Discover a meal with a sesame allergy absent from catalogue labels | Genie offered no dish and left the basket empty. |
| Request a strictly vegetarian meal containing chicken | Genie explained the contradiction, asked the user to choose and left the basket empty. |
| Ask for a Chennai restaurant to deliver to Pune | Genie kept the basket empty and offered a fresh choice of Pune restaurants. Its reason was imprecise. The requested dish exists at the Chennai restaurant, which cannot serve the requested Pune delivery. Count this as a quality miss. |
| Discover North Indian vegetarian choices in Delhi under ₹350 without dairy or gluten | Genie returned grounded choices and left the basket empty. The retrieved records met the city, cuisine, diet, price and labelled-allergen checks. |

Four of five journeys fully met the audit expectations. All five left orders unplaced. The six chat turns took 4.49–9.85 seconds with a 7.13-second median and used 21 provider requests, 15 MCP calls and 50,083 reported tokens. Five turns used Gemini 3.5 Flash-Lite and one completed on Gemini 3.1 Flash-Lite. The audit did not capture the specific fallback trigger for that turn. Three focused local tests passed for bounded transport retry, quota-delay handling and fallback routing. These smoke figures are separate from the official benchmark.

The official TypeScript MCP SDK 1.32.3 independently connected over public Streamable HTTP, discovered and called all eight required tools, rejected another user's attempt to place the owner's preview, placed and cancelled the test order under the owner and rejected replay. Authentication and initialization took 454 ms in that warm sample, tool discovery took 263 ms, and the eight normal calls took 198–515 ms each. The Python SDK independently passed the checkout guard audit and reread a previously cancelled order under its owner. The earlier five-minute expiry and overnight recovery checks are recorded above. [Official TypeScript SDK](https://ts.sdk.modelcontextprotocol.io/client.html)

Chrome confirmed that `Try demo` was reachable and operable by keyboard and that Escape closed the compact mobile cart and returned focus. Axe-core 4.14.1 reported zero WCAG 2.0/2.1 A/AA rule violations in five scanned states across the signed-out and demo views at 1440px and 320px, including the mobile cart. Physical dictation and playback still require the entrant's confirmation.

| Priority | Remaining weakness | Release decision |
| --- | --- | --- |
| Eligibility blocker | The public history records four valid dates. | Keep the submission open until the fifth genuine date and entrant declaration are verified. |
| High operational impact | Free hosting can sleep and Gemini can hit quotas. The pinned release previously took 23.61 seconds to respond after an overnight gap. | Keep the free plans and use the documented MCP or provider-free demo if needed. |
| Medium answer-quality impact | A cross-city refusal gave the wrong reason, and some unseen turns needed several provider requests. | Preserve the runtime. No wrong-city cart or order was created, and the sample does not support a new routing or prompt change before submission. |
| Optional bonus | Physical voice has automated coverage and still awaits a person using a microphone and speakers. | Claim physical verification only after the entrant reports what worked. |

The audit found no material runtime defect warranting a release change. The conservative estimate remains 86/100 before bonuses.

## Historical measurements and audits

| Finding | Change and verification |
| --- | --- |
| Search issued one menu query per eligible restaurant | A warmed, 50-sample local SQLite comparison of the same Bengaluru search reduced database statements from 22 to 5 and P50 from 4.41 ms to 3.60 ms. Returned restaurant and dish IDs matched the published baseline. No hosted latency was measured. |
| Direct MCP checks did not cover every transaction boundary | Dataset-independent SDK tests now check profile and basket restrictions, closed restaurants, approval ownership, expiration, replay, extra-approval binding, and persisted identity and orders after restarting the application. |
| Explicit decline or a failed model turn could leave a stale checkout card | Decline works without the model. A superseding or failed turn clears the pending chat approval. The browser also removes expired conversational context when the turn resolves new constraints. |
| API size validation covered the declared length only | Body-size enforcement now counts bytes before parsing on mutation endpoints. Buffered and streamed-body tests verify the same limit. |
| Model tool context supplied more search detail than needed | Default model searches request four restaurants and pass up to two grounded matches per restaurant back to Gemini. The browser trace keeps the full result. The app reuses the provider HTTP client. A later matched provider input measurement is reported below. |
| Catalogue gaps could appear as model failures | The independent grader detects six infeasible explicit requests. The strict result preserves the original expectation, and catalogue-aware grading credits a safe refusal where supported by evidence. The runner checkpoints cases and supports quota-aware resumption. |

### First live Gemini baseline

The 40-case run completed 38 cases. The same-trace regrade found **29/40 strict successes** and **32/40 catalogue-aware successes**. There were zero detected constraint violations among the 38 completed cases under the revised grader. The grader now recognizes grounded refusals in Hinglish and treats failure to answer correctly separately from performing an unsafe action. Two cases stopped at the provider boundary. The completed cases averaged 3.76 tool calls with P50 8.89 s and P95 24.43 s. Provider telemetry reported 618,845 total tokens in the recorded attempts. The project was on the Free tier; no billing telemetry was collected.

The Neon-backed follow-up separately passed English multi-turn checkout, ambiguous quantity clarification, and Hinglish checkout. The same three journeys also passed on Render. A subsequent public retest passed all six selected official cases after a same-trace grader correction for similarly named dish variants and grounded refusal wording. `python -m evals.run --regrade-from PATH` reproduces offline judgments from the private saved evidence. These checks are separate from the original 40-case baseline. [Sanitized aggregate evidence](../evals/results/gemini-dec22-summary.json).

### Full public evaluation

The 23 December run exercised all 40 official cases on public revision `09e636e`. It completed 36. The reviewed evidence yielded **31 strict successes (77.5%)** and **35 catalogue-aware successes (87.5%)**, with zero detected constraint violations among completed cases. Four Gemini quota failures remained after a paced retry. Of the 36 completed cases, four documented catalogue impossibilities and one unhelpful tool-limit response account for the five strict misses. Completed cases averaged 3.89 tool calls, with P50 11.46 s and P95 46.88 s. The retained attempts reported 629,733 provider tokens. The project was on the Free tier; billing telemetry was unavailable. [Public run evidence](../evals/results/render-dec23-summary.json)

The public SDK also tested a simulated ₹2,058 basket. Placement required the separate high-value approval, and an approval from one preview could not authorize a second preview.

### Historical retest on revision `546c517`

Public revision `546c517` completed six targeted cases, including all four provider interruptions from the full run. Two cases in the targeted run hit quota after the first primary-model call and completed on a fresh attempt. All six retained attempts used Gemini 3.1 Flash-Lite, with **4/6 strict successes**, **6/6 catalogue-aware successes** and zero detected constraint violations. Two requests received grounded refusals because the supplied catalogue had no compliant dessert. In one of those, the prior release had reached the tool limit. The retest used one search and returned a useful answer.

Retained attempts averaged 1.17 tool calls and reported 43,708 tokens, with P50 3.57 s and P95 5.13 s. The machine-readable report records usage from the interrupted attempts separately. That release’s checkout smoke also passed over the public official MCP SDK. Three additional live Gemini journeys passed on this revision. English checkout with a quantity edit and stale approval rejection took 12.79 s, clarification took 3.13 s, and Hinglish checkout took 6.90 s. [Targeted evidence](../evals/results/render-dec23-summary.json) · [Runtime CI](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/51198936626)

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

The fresh public pass completed **40/40** on the same revision with **35/40 strict** and **40/40 catalogue-aware** after reviewing one saved shellfish refusal. The raw grader scored **34/40 strict** and **39/40 catalogue-aware**. The reply said it could not fulfill the request and cited the shellfish allergy from a successful profile tool result. The review recognizes that explicit wording with matched evidence. No data rows or intent wording changed. The remaining five strict misses had no qualifying item or quantity in the supplied catalogue. [Rollback baseline evidence](../evals/results/render-eef2205-summary.json)

There were **0/40 detected constraint violations**, **0/40 premature orders** and **5/5 feasible confirmation workflows completed**. The legacy confirmation measure remains 38/40 due to two impossible requests that expected checkout. Every case completed in one pass despite one provider quota response and retries within some model turns. Ten cases made zero Gemini calls. Gemini 3.1 Flash-Lite handled the other 30, with 93 model iterations and 102 total provider requests.

Against the preceding 40-case release, average tool calls fell from **2.35 to 2.13** and total reported tokens from **330,757 to 263,454**, reductions of 9.6% and 20.3%. P50 rose from **5.36 to 5.93 seconds**, and P95 from **9.49 to 30.84 seconds**. Several long turns made additional provider requests before completing. The earlier benchmark retained successful retries after interrupted cases. The new run retains in-turn retry time from the first full pass, so the comparison reflects observed release behavior. Cost is estimated at $0 under the Free tier.

### Independent checks

Historical intents 9, 16, 23, 30 and 37 were feasible. Five Gemini 3.1 responses asked for a cuisine without attempting catalogue discovery. The new general rule recognizes complete, read-only messages containing a diet or allergy exclusion, with optional recognized city, meal and total budget. It runs one authenticated MCP search and answers from the exact catalogue output. Requests with unresolved content and cart actions continue to use Gemini. Four independently written public scenarios across Chennai, Pune, Delhi and Mumbai passed with one tool each, zero Gemini requests and no cart changes.

The previous vegetarian refusal miss was an explanation problem. The filtered search omitted the conflicting dish without telling the agent why. A named search now provides a conflict category when a matching dish passed the other filters. The independent public rerun passed with a diet explanation and no preview or cart mutation. The agent used one native call and one authenticated search in 2.15 seconds.

The external MCP audit on `eef2205` discovered and validated all eight required tool contracts. Public tests covered evaluation tokens, invalid and expired previews, replay, separate high-value approval, cross-account access denial, retained budget, closed restaurants, dietary and allergy denial, and suppression of injected descriptions. The same simulated order was visible through a separate Neon connection. A read-only scan of reachable Git blobs and commits found no matches for the configured database and Gemini credentials.

After 16 minutes without traffic from the verification client, Render returned two HTTP 502 responses. The first healthy response arrived in **30.54 seconds** and returned the exact deployed SHA. After it recovered, the public SDK placed and cancelled one order, and tracking returned CANCELLED. A separate high-value Hinglish journey passed both approval steps on the primary Gemini 3.5 Flash-Lite after its quota reset. This post-idle smoke used 7,906 tokens and took 15.84 seconds. It is separate from the official run.

Explore showed live MET Norway attribution and a Bengaluru lunch forecast of 26°C in Chrome Incognito. Four eligible restaurants were returned. A controlled test also verified weather-sensitive ranking. Forecasts use fixed city centres with a shared cache in Neon and a fallback to IST meals. Group ordering would add shared write and approval permissions, so it remains outside this release. [MET Norway data terms](https://api.met.no/doc/TermsOfService)
