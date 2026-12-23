# Twiggy Genie

Twiggy Genie is a simulated food-ordering assistant for India AI Open Round 2. It searches a real catalogue, respects dietary and allergy constraints, and keeps checkout under the user's control. Genie and external MCP clients call the same authenticated tools, backed by a shared Commerce API service.

- **Public source** · [GitHub](https://github.com/Aadit5gupta/twiggy-genie)
- **Local application** · `http://127.0.0.1:8000`
- **Local MCP** · `http://127.0.0.1:8000/mcp`
- **Public application** · [Twiggy Genie](https://twiggy-genie-gfap.onrender.com/)
- **Public interfaces** · [MCP](https://twiggy-genie-gfap.onrender.com/mcp) · [OpenAPI](https://twiggy-genie-gfap.onrender.com/docs) · evaluation token `POST /api/eval/token`

![Twiggy Genie on desktop](frontend/screenshots/genie-desktop.jpg)

[Mobile screenshot](frontend/screenshots/genie-mobile.jpg)

## Run locally

Use Python 3.12 and Node.js 24 or newer. Place the organizer's `restaurants.json`, `dishes.json`, and `intents.json` at the project root or point `TWIGGY_DATA_DIR` to their directory. The public repository excludes the supplied dataset because redistribution rights are unverified. For the dataset audit, keep the two CSV equivalents in the same directory.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --port 8000 --env-file .env
```

Startup creates and seeds the SQLite database. Set `DATABASE_URL` for PostgreSQL. Add a free-tier `GEMINI_API_KEY` in the ignored `.env` for natural-language chat. Manual catalogue browsing, cart, confirmation, order history and tracking work independently of the model. API docs are available at `/docs`.

## Demonstration logins

Choose **Try demo** in a fresh browser session to obtain an isolated Bengaluru vegetarian profile with a peanut allergy and ₹500 budget. To test regular email and password login, create a disposable account and print its generated credentials locally.

```sh
python scripts/demo_login.py --base-url http://127.0.0.1:8000
```

Sign in with the printed email and password. Use synthetic delivery data in demonstrations. There is also an [AI usage log](docs/ai-usage.md) and a [project walkthrough and interview guide](docs/project-guide.md).

## Connect an MCP client

Create a fresh evaluation identity. The response contains exactly `{"token":"..."}`. No registration is needed.

```sh
curl -fsS https://twiggy-genie-gfap.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use **Streamable HTTP** at `https://twiggy-genie-gfap.onrender.com/mcp`. Send `Authorization: Bearer <token>` on every MCP request. The [SDK smoke script](scripts/mcp_smoke.py) initializes a real client and verifies a complete order:

```sh
python scripts/mcp_smoke.py https://twiggy-genie-gfap.onrender.com --timeout 120
```

| Mandatory tool | Typical arguments |
| --- | --- |
| `search_restaurants` | `dish_name`, `city`, `diet`, `allergens`, `budget`, `quantity`, `max_eta_minutes` |
| `get_menu` | `restaurant_id` |
| `add_to_cart` | `dish_id`, `quantity`, optional `constraints` |
| `view_cart` | None |
| `preview_order` | None |
| `place_order` | `confirmation_id`, optional `approval_id` |
| `track_order` | `order_id` |
| `cancel_order` | `order_id` |

With the example profile, read menu `R001`, add one `D0001`, and request a preview. Confirm the displayed ₹343 order before passing its confirmation ID to `place_order`. Above ₹2,000, call `approve_high_value_order` in a separate approval step, then pass the returned approval ID to placement. Genie keeps these identifiers outside the model. External clients are responsible for collecting human approval.

Cart-edit tools also support set-quantity, atomic replacement, removal and clearing. The basket supports one restaurant, and delivery, taxes and service fees are ₹0 in the simulator. `is_open` is the authoritative snapshot of restaurant availability. Opening-hour strings are displayed as catalogue metadata. The ETA is the longest item preparation time plus simulated travel from the restaurant to the delivery coordinates or documented city centre.

## Verify and evaluate

```sh
python scripts/audit_data.py
python -m pytest -q
python -m scripts.deployment_preflight --gemini
python -m evals.agent_smoke --base-url http://127.0.0.1:8000
python -m evals.run --base-url http://127.0.0.1:8000 --limit 40
```

Verification passed 94 local Python tests, the PostgreSQL transaction check against PostgreSQL 17 in CI, and six Chromium scenarios. Browser checks cover account flows, checkout, streaming, mobile navigation, meal suggestions, editable voice drafts and sending visible reply text to a speech-synthesis test double. English checkout with edits, clarification, and Hinglish checkout passed separately on the public Render service with Neon PostgreSQL. [First live measurements](evals/results/gemini-dec22-summary.json)

The **original full public Render run** on `09e636e` attempted 40 official cases and completed 36. The original reviewed result was **31/40 strict (77.5%)** and **35/40 catalogue-aware (87.5%)**, with zero detected constraint violations among completed cases. Completed cases averaged 3.89 tools and had 11.46 s P50 and 46.88 s P95 latency. The retained attempts reported 629,733 tokens. [Original public evaluation evidence](evals/results/render-dec23-summary.json)

A separate public retest on `546c517` completed all six targeted cases after two quota retries. Gemini 3.1 Flash-Lite handled all six completed attempts, including the four cases interrupted in the original full run. Results were **4/6 strict** and **6/6 catalogue-aware**, with zero detected constraint violations. The retained attempts averaged 1.17 tools, with 3.57 s P50, 5.13 s P95 and 43,708 tokens. [Earlier public retest evidence](evals/results/render-dec23-summary.json)

The current deployed revision, `992e009`, completed **all 40 official intents** after retrying infrastructure errors on that same commit. It scored **30/40 strict** and **35/40 catalogue-aware**. There were zero detected constraint violations or premature orders. All five feasible measured checkout workflows completed with confirmation. Gemini 3.1 Flash-Lite handled all 40 retained model turns. They averaged **2.35 tools**, took **5.36 s P50** and **9.49 s P95**, and reported **330,757 tokens**. The independent constrained swap and high-value Hinglish checkout passed. A vegetarian refusal preserved an empty basket but missed the diet explanation. [Fixed-revision evaluation](evals/results/render-992e009-summary.json)

The [dataset audit](docs/dataset.md) documents inconsistent inputs. The improved evaluator identifies six explicit requests without a qualifying catalogue match under their recorded conditions. The evaluator stores a machine-readable report and labels infrastructure failures separately. Use `--case`, `--interval`, and `--resume` to run in quota-safe batches. Reports checkpoint after each case. Local traces default to the ignored `evals/private/` directory. Use `--regrade-from` with a saved trace to apply evaluator fixes without calling Gemini again.

For a release benchmark, supply the full deployed Git SHA as `--revision`. The evaluator checks it against the Render health header around the run and preserves checkpoints if the origin becomes unavailable. Run `python -m evals.agent_smoke --base-url https://twiggy-genie-gfap.onrender.com --unseen` for the independent cart-swap, high-total Hinglish and vegetarian refusal journeys.

| Milestone | Status |
| --- | --- |
| M1 Authentication and data | Local signup and login tested. Public evaluation tokens and persisted Neon orders verified. |
| M2 Commerce API | Local lifecycle tests and public simulated ordering passed. |
| M3 MCP | All eight mandatory tools verified on the public service with the official SDK. |
| M4 Genie | Genuine Gemini ordering, clarification and Hinglish passed on the public service. |
| M5 Guardrails | Verified locally through REST and MCP |
| M6 Evaluations | All 40 official cases completed on one public revision after infrastructure retries. |
| G1 Streaming and tool trace | Real tool events and checkout streamed on the public service. |
| G2 Preference memory | Verified locally from simulated order history |
| G3 Live tracking | Public SSE delivered both PLACED and ACCEPTED events. |
| Time-of-day recommendations | Verified locally using the user profile, catalogue and India Standard Time |

See [architecture](ARCHITECTURE.md), [security](SECURITY.md), [deployment](docs/deployment.md), [demo](docs/demo.md), and [competition handoff](docs/competition.md).

## Known limitations

- The public app runs on a Free Render service. It can cold-start after inactivity.
- The external MCP server enforces a preview ID and separate high-value approval where applicable. The human approval event belongs to the external client's UI.
- Delivery is simulated. Allergen checks use catalogue labels and cannot verify kitchen handling.
- Live language-model results depend on the provider and quota. Native function calling and one Hinglish checkout passed. The official suite still contains failures.
- Browser dictation and read-aloud use Web Speech where supported. Automated tests check draft-only dictation, text fallback and the browser speech request. Physical microphone and speaker output remain unverified.
- The competition requires genuine commits across five days. The repository currently records work on 21, 22 and 23 December 2026.

Read the [submission description](docs/submission.txt) and the [verification report](docs/verification.md) before submitting.
