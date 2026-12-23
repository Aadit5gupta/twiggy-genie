# Twiggy Genie project and interview guide

Twiggy Genie lets a user discover food, build a cart and place a simulated order. Gemini interprets the conversation and proposes typed calls. The Commerce service checks the catalogue, ownership and transaction state. Genie and external assistants use the same MCP server, so the permission and checkout rules apply even when the browser is absent.

**30-second introduction**

“Twiggy Genie lets you order a simulated meal by describing what you want in a chat. You can give it a budget, diet and allergies, then see the options it found and the changes to your cart. You review the exact order before anything is placed. The same food and checkout rules apply when an external AI assistant uses Twiggy’s tools.”

**Two-minute technical pitch**

“Start with a shopper who asks for a vegetarian dinner under ₹400 and excludes dairy. Twiggy can treat that as a complete discovery request. It calls an authenticated search tool and returns choices from the supplied catalogue. For a multi-turn command such as ‘make it two’, Gemini selects from the actual MCP tool schemas. Each completed tool call streams to the browser and can be expanded during the demo.

“Commerce applies the shopper’s diet, allergen list and budget to the whole basket. The model can suggest changes and prepare a preview. For placement, the server requires explicit approval of an exact basket that expires after five minutes. Above ₹2,000 it requires an additional approval bound to that preview. PostgreSQL serializes writes for the account, so simultaneous requests cannot create duplicate orders from the same preview.

“An external agent connects to the same MCP endpoint with its own evaluation token. The public app runs on Render with Neon for persistent orders. An official 40-intent run checks the replies against the source catalogue and reads the actual cart and orders before and after approval. The report gives raw and reviewed scores, latency, provider calls and tokens for one pinned commit. The provider and free host have availability limits, and I can independently demonstrate the catalogue and transaction rules through the SDK.”

## 1. Architecture and source map

```mermaid
flowchart LR
    UI[React browser] -->|Account, browse, cart and orders| REST[FastAPI REST]
    UI -->|Authenticated chat and SSE| Agent[Genie agent]
    External[External MCP client] -->|Bearer on protocol requests| MCP[MCP Streamable HTTP]
    Agent <-->|Function declarations, calls and results| Gemini[Gemini API]
    Agent -->|Official Python SDK client| MCP
    REST --> Commerce[Commerce]
    MCP --> Commerce
    Commerce --> Policy[Diet, allergy, ranking and ETA]
    Commerce --> DB[(SQLite or PostgreSQL)]
    DB --> Tracking[Order status reconciliation]
    Tracking -->|SSE snapshots| UI
```

| Source | Responsibility and good entry point |
| --- | --- |
| [backend/main.py](../backend/main.py) | `create_app` wires FastAPI, database initialization, middleware, REST, MCP, tracking SSE and the built frontend. |
| [backend/models.py](../backend/models.py) | Pydantic contracts for profiles, filters, cart items, previews, orders and stable errors. Shared input types include strict integer quantity and budget. |
| [backend/database.py](../backend/database.py) | SQLAlchemy Core tables, seed loading, SQLite and PostgreSQL configuration, commit/rollback and write serialization. |
| [backend/commerce.py](../backend/commerce.py) | Account, catalogue, cart, checkout, history and preference operations. Start with `search`, `mutate`, `preview` and `place`. |
| [backend/policy.py](../backend/policy.py) | City and allergen aliases, diet and constraint precedence, Haversine ETA and name matching. Start with `dish_violation` and `merged_constraints`. |
| [backend/discovery.py](../backend/discovery.py) | `dietary_search` recognizes fully understood read-only discovery requests and returns typed search filters. |
| [backend/mcp_server.py](../backend/mcp_server.py) | Authenticated Streamable HTTP, typed MCP functions and the adapter into the same Commerce methods used by REST. |
| [backend/agent.py](../backend/agent.py) | `Gemini` handles provider requests. `ChatTurn` orchestrates real MCP calls and explicit actions. `install_agent` registers the SSE route and scopes conversation state. |
| [frontend/src/App.tsx](../frontend/src/App.tsx) and [frontend/src/api.ts](../frontend/src/api.ts) | Browser authentication state, navigation, cart reconciliation, typed requests and the SSE reader. |
| [frontend/src/chat.tsx](../frontend/src/chat.tsx), [account.tsx](../frontend/src/account.tsx) and [commerce.tsx](../frontend/src/commerce.tsx) | Chat and preview rendering, account/profile forms, browse, cart, orders and tracking. |
| [backend/weather.py](../backend/weather.py) and [frontend/src/voice.tsx](../frontend/src/voice.tsx) | `CityForecasts.get` caches city-centre forecasts. `VoiceInput` and `ReadReply` wrap browser speech capabilities. |
| [evals/run.py](../evals/run.py), [scripts/mcp_smoke.py](../scripts/mcp_smoke.py) and [backend/tests](../backend/tests) | Official-intent evaluation, external SDK smoke test, and deterministic and integration tests. |
| [Dockerfile](../Dockerfile) and [GitHub Actions workflow](../.github/workflows/ci.yml) | Single-origin container build and repeatable source checks. |

## 2. Trace a REST request and an MCP request

### Identity first

A normal signup hashes the password with Argon2 and creates a user, initial profile and empty version-zero cart. Login verifies the hash and issues a random bearer token. The database stores token digests and expiry timestamps. Normal tokens last seven days, evaluation tokens one day. Logout revokes the presented bearer. The authenticated account ID comes from the token lookup.

The automated integration begins with `POST /api/eval/token`. Its request accepts `diet`, `allergens`, `city` and optional `budget`; city is required and the other profile values have defaults. Its response is exactly an object with `token`. Each request creates a separate user and cart. Ordinary accounts must save a delivery address before checkout. A city-only evaluation account can place a simulated order using the city-centre ETA.

The browser sends the bearer on subsequent REST and chat requests. The MCP adapter also validates the bearer on protocol requests, including initialization and tool discovery. It puts the derived account ID into request scope. Tool schemas contain commerce identifiers such as `dish_id`, with no caller-supplied account ID. Scoped database queries enforce ownership on previews and orders. The browser, MCP transport and database each enforce their own part of this boundary.

### REST lifecycle

| Action | Main endpoints |
| --- | --- |
| Account and profile | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET/PUT /api/profile` |
| Evaluation identity | `POST /api/eval/token` |
| Discover catalogue | `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}/menu` |
| Cart | `GET /api/cart`, `POST /api/cart/items`, `PATCH/DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart` |
| Preview and commit | `POST /api/orders/preview`, `POST /api/orders/high-value-approval`, `POST /api/orders` |
| Orders | `GET /api/orders`, `GET /api/orders/{order_id}`, `POST /api/orders/{order_id}/cancel`, `GET /api/orders/{order_id}/events` |
| Preference memory | `GET/DELETE /api/preferences` |
| Conversational commerce | `POST /api/chat` |

For example, `POST /api/cart/items` validates the body and bearer, then calls `Commerce.mutate(uid, "add", ...)`. The service reads the persisted cart, profile and actual dish price, computes the proposed basket and commits only if policy accepts it. The REST response is the resulting cart. A failure returns a structured `code` and `message` in the REST error envelope.

### MCP lifecycle

MCP is the integration protocol between an assistant runtime and the food-ordering service. Clients connect to `/mcp` using the official SDK's Streamable HTTP transport, authenticate, initialize, list tools and call tools by name. Twiggy's SDK server is stateless at the HTTP transport layer and uses JSON responses. Stateful carts and orders live in the database.

| MCP tool | Input and result |
| --- | --- |
| `search_restaurants` | Optional name, city, cuisine, diet, budget, quantity, allergy, spice, ETA and other filters. Returns matching restaurants and representative dishes. |
| `get_menu` | Takes `restaurant_id`. Returns restaurant metadata and menu dishes that pass the authenticated profile's dietary and allergen filters. Booking viability is rechecked on mutation and checkout. |
| `add_to_cart` | Takes `dish_id`, quantity and optional constraints. Validates the full resulting cart and returns the new snapshot. |
| `view_cart` | Reads the authenticated cart without input parameters. |
| `preview_order` | Validates the complete authenticated cart and returns a snapshot and confirmation ID. |
| `place_order` | Takes the confirmation ID and, above ₹2,000, its associated approval ID. Returns the stored order on success. |
| `track_order` | Takes `order_id`. Returns the owner's order and reconciled timeline. |
| `cancel_order` | Takes `order_id`. Cancels an eligible owned order. |

Additional tools expose `get_profile`, `order_history`, `update_cart_item`, `replace_cart_item`, `remove_from_cart`, `clear_cart` and `approve_high_value_order`. MCP publishes typed input and output schemas, including structured business errors. The SDK output carries a JSON object used by the agent. A direct MCP cart mutation calls the same `Commerce.mutate` service as the REST example.

## 3. Database schema and persistence

| Table | Key fields and invariants |
| --- | --- |
| `users` | UUID primary key, unique nullable email, password hash, JSON profile and `profile_version`. Evaluation identities have no email or password. |
| `tokens` | Digest primary key, indexed user foreign key and expiry. The database never needs the raw bearer value. |
| `restaurants`, `dishes` | Original supplier IDs, city and restaurant dimensions, and dish attributes. The indexed dish restaurant foreign key preserves catalogue relationships. |
| `carts`, `cart_items` | One cart per user with version and JSON constraints. One line per user and dish with persisted quantity. Current prices come from the catalogue. |
| `confirmations` | Digest primary key, indexed owner, full snapshot, profile version, expiry, consumed flag and optional approval digest. |
| `orders` | Order UUID, indexed owner, unique confirmation digest reference, placement time, cancellation time and checkout snapshot. |
| `order_items` | Composite order/dish key. Stores a purchased item snapshot, including its quantity and unit price, so historical receipts remain stable when the catalogue changes. |
| `order_events` | Composite order/status key and timestamp. Prevents duplicate persisted lifecycle events for an order. |
| `preference_settings` | Last clear time per user. Preference aggregation uses subsequent eligible order history. |

SQLAlchemy Core creates the schema and loads the canonical JSON files on an empty catalogue. Catalogue writes are transactional and a PostgreSQL advisory transaction lock protects the seed check and insert. The local file defaults to `twiggy.sqlite3`. The supplied CSVs are validation inputs for [the dataset audit](dataset.md). The audit verified 120 restaurants, 3,000 dishes and 40 intents, along with JSON/CSV parity and original identifiers. The private dataset is separate from public source.

User-scoped writes serialize through `BEGIN IMMEDIATE` in SQLite and a user row lock in PostgreSQL. The local suite exercises SQLite. The frozen version passed the PostgreSQL transaction check in CI and the concurrent placement audit on hosted Neon. [Frozen CI](https://github.com/Aadit5gupta/twiggy-genie/actions/runs/51354174351) · [Public evidence](verification.md)

## 4. Native tool calling and orchestration

1. The browser sends a message, a conversation ID and optionally an explicit action to `POST /api/chat`, then reads the SSE response.
2. Genie reserves that account and conversation's active turn and opens an MCP client using the caller's bearer. It initializes against the actual `/mcp` endpoint.
3. In a model-driven turn it discovers MCP tools, takes an allowlisted subset and converts each tool's JSON Schema into a Gemini function declaration. It removes schema annotations while keeping argument validation and constraints. The provider call uses the native `generateContent` API with automatic function selection.
4. Gemini returns typed `functionCall` parts. Genie verifies that the name is in the discovered set and that the arguments have object shape. Further type, policy and ownership validation occurs in MCP and Commerce. Calls execute in their returned order.
5. Genie sends allowlisted results back as `functionResponse` parts. It echoes the provider call ID when present and preserves original model content, including opaque thought signatures, within that turn. Those signatures support the provider's continuation protocol and stay outside the UI.
6. Gemini receives the results and can choose another tool or return final text. Identical catalogue reads reuse their result within a turn, clearing after a basket mutation. The chosen dish retains hard bounds from its search. A successful terminal preview produces the final checkout summary without another model request. The turn is bounded by eight model iterations, 12 tool calls and a 95-second deadline.
7. The browser receives real tool start and completion events, state updates, previews and final text. The agent emits usage from provider metadata when available. SSE carries application events immediately and delivers the complete model reply when the provider finishes.

The model can discover items, update the cart, prepare a preview and read order history. Place and high-value approval are implemented as explicit application actions; they are excluded from the model's tool set. Its proposed cancellation tool checks the referenced order through MCP tracking and records a pending cancellation. The following explicit user action performs the cancellation call.

Genie keeps up to eight recent messages per session, 512 sessions with a one-hour idle lifetime, and eight simultaneous model turns per process. It trims long prior assistant replies and retains the user's text. Cart state outlives a conversation because the cart belongs to the authenticated account in the database. New chat conversations share the user's cart but have separate pending actions. A Gemini quota error can route a new turn to the fallback. An active turn with a native continuation stays on the original model.

Each provider attempt has a separate connection and read timeout. The application permits a bounded retry for a transient failure while preserving the overall turn deadline. The browser shows plain-language progress and can expand filtered tool inputs and outputs. If a user adds a recommendation from the trace-backed cards, the app carries that search's hard constraints into the Commerce API.

## 5. Recommendations and constraints

### Filter, then score

Search selects the requested city, or the profile city when omitted. It filters restaurant availability, requested name, cuisine and minimum rating. Each dish is filtered by matching text, diet, Jain requirement, listed allergens, spice level, unit price, quantity-adjusted total and ETA. For example, an item costing ₹343 fails a ₹600 search budget for two because the line total is ₹686. Search checks the queried quantity of that item; mutation checks that line plus every existing cart line.

The text matcher case-folds and tokenizes names. It applies a simple plural normalization, requires all query terms, and distinguishes exact token sequences, contiguous phrases and other term matches. This gives transparent behaviour at the supplied catalogue size and has limited typo and synonym coverage.

```text
score =
    0.45 × text relevance
  + 0.20 × dish rating / 5
  + 0.15 × restaurant rating / 5
  + 0.12 × max(0, 1 - ETA minutes / 90)
  + 0.08 × max(0, 1 - price in rupees / 800)
```

Restaurants are ranked by their best dish score with a 0.02 preference bonus for historically ordered cuisines. Ties use stable IDs. Search returns at most four dishes per matching restaurant and applies the requested restaurant limit. Per-user memory counts quantities ordered, ignores cancelled orders and exposes top cuisines, dishes and average spice level. Clearing preferences sets a cutoff and retains order history. The bonus applies after all hard constraints.

### Shared guardrails

- **Diet.** Jain requires a vegetarian dish and the Jain-friendly flag. Vegetarian permits vegetarian food. Eggetarian permits vegetarian and egg. Nonveg accepts all supported dietary categories. Request constraints can tighten the profile.
- **Allergens.** Profile and request exclusions are unioned after normalization. For example, groundnut maps to peanut and prawn to shellfish. An unknown excluded term makes catalogue compliance unverifiable and blocks a recommendation or mutation. The system checks declared tags and has no kitchen cross-contact information.
- **Basket.** Quantities are strict integers in the range 1–50 per dish. Cart totals use integer rupees, stored catalogue prices and zero simulated fees. One cart serves one restaurant. The profile must match its delivery city and the restaurant must be marked open at checkout.
- **Persistent request limits.** Cart constraints merge to the most restrictive diet, budget and ETA, with intersecting spice ranges and unioned allergen exclusions. Emptying or completing the basket resets its request constraints. The default profile budget remains in effect. Searches for replacements can opt into these cart constraints with `use_cart_constraints`.
- **ETA.** The server uses destination coordinates when present for the matching city. Otherwise it uses a city centre. For each dish, it adds four minutes of handling and the ceiling of travel at 28 km/h over 1.2 times the Haversine distance. A basket uses its longest item ETA, modelling preparation as parallel. Opening-hours strings are displayed and the `is_open` snapshot governs availability.
- **Catalogue trust.** The organizer provided eight restaurant descriptions containing embedded instructions. The public restaurant schema excludes descriptions and the agent builds model context from allowlisted structured fields. Tool data cannot grant authority. Sensitive transaction IDs and delivery-address fields are excluded from model tool results. Free-text chat still travels to the configured provider, so use synthetic details when demonstrating.

For the Pune paneer biryani request, the correct user outcome depends on the actual catalogue. That dish exists in other cities and the Pune profile's supplied budget is ₹400. For the request naming Spice House 7, the supplied catalogue has no restaurant with that exact name. R007 is Dosa Junction 7. Existing data and constraints still govern any alternative. These are evaluation discrepancies, with original expectations preserved in the supplied data.

## 6. Confirmation, atomic placement and lifecycle

### Two distinct responsibilities

**Genie collects user approval.** A preview event includes the exact cart, price, estimated delivery, expiry and a browser reference. Genie binds it to the authenticated conversation and keeps the underlying confirmation ID server-side. Explicit buttons pass the reference so stale cards cannot act on a replacement preview. Exact conversational affirmations can act on a currently offered preview. If extra approval is required, Genie asks for it and issues a fresh browser reference for the final decision.

**Commerce verifies transaction invariants.** Preview calculates the cart under current policy, writes a five-minute record and returns a random confirmation ID to the authenticated caller. The record stores the digest, owner, expected basket, price/quantity snapshot, address, versions and expiry. A separate high-value approval produces a second random value bound by digest to that same preview. On placement Commerce validates ownership, expiry, consumption, profile/cart versions and the full recalculated snapshot. It verifies the second approval above ₹2,000.

Within one transaction Commerce marks the confirmation consumed, stores the order and purchased line snapshots, inserts the initial event and clears and versions the cart. The unique order confirmation relationship is a persisted backstop against duplicate commits. Reusing the same preview yields a consumed error. A competing different preview for the same previous cart version becomes stale when the first placement changes that version.

An external authenticated MCP or REST client gets the protocol confirmation ID. Returning it proves access to that preview for that account. Human approval depends on that client's interface. In Genie the user action is explicitly separate from the model turn.

### Simulated lifecycle

```text
PLACED (0s) → ACCEPTED (12s) → PREPARING (25s)
            → OUT_FOR_DELIVERY (65s) → DELIVERED (115s)
CANCELLED is available before OUT_FOR_DELIVERY.
```

Placement stores the timestamp. Tracking and history derive elapsed stages and insert missing lifecycle events. This recovers after a process restart with no background worker. Cancellation stores its timestamp, freezes the progression and is repeatable without additional cancellation effects. Tracking SSE sends the current state, then polls the backend every two seconds and emits changes. A reconnect begins with a fresh state snapshot. The compressed timeline is for demonstrations and is independent of the customer-facing ETA calculation.

## 7. Browser integration, tests and operations

The React interface provides signup, profile onboarding, a conversation view, catalogue browsing, cart controls and order history. The browser stores the bearer in `sessionStorage` and keeps the conversation list in React state. The authenticated user can browse, edit a cart and manually review and confirm checkout when the model provider is unavailable. The API wrapper uses `fetch` with bearer headers for both ordinary requests and SSE. It decodes fragmented UTF-8 and waits for complete frames. Tool events update the visible interaction, and a cart fetch after each chat turn reconciles the interface with persisted state. The tracking view reconnects after interrupted streams.

### What verification supports

| Evidence | What it supports |
| --- | --- |
| Backend tests | Cover authentication, retained constraints, expiry, replay, isolation, high-value approval and concurrent submission. CI also runs the PostgreSQL transaction check with an isolated PostgreSQL 17 instance. |
| Catalogue safety integration tests | The actual eight injected descriptions stay out of MCP results. The actual closed restaurant records cannot enter an orderable cart. |
| Agent integration test | A controlled model fixture drives real SDK tool calls, the function-call ID and thought signature survive continuation, and database placement follows separate approval. The model fixture does not measure model reasoning or prediction quality. |
| External SDK smoke test | The public Streamable HTTP server supports authenticated initialization, typed discovery, full checkout, policy rejection and replay prevention. |
| Frontend TypeScript check | The UI passed `tsc --noEmit` with the checked-in configuration. |
| Official-intent runs | The baseline and subsequent fixed-release reports describe observed quality, latency, tokens and provider interruptions. [Verification report](verification.md) |
| Hosted application | Render serves the public application, and Neon stores orders. The deployed demo and current meal suggestions were checked in Chrome Incognito. |

The evaluator in `evals/run.py` creates a fresh evaluation identity per intent, observes the real SSE trace and reads cart and order state. It sends scripted approval only after an actual preview and matching state. It verifies the declared Render Git SHA, checks source catalogue facts and records infrastructure failures. Reviewed reports distinguish feasible checkout workflow completion from premature placement and record strict and catalogue-aware results. Public reports omit the source prompts and trace payloads. [Verification report](verification.md)

```sh
python scripts/audit_data.py
python -m pytest -q
npm --prefix frontend run typecheck
npm --prefix frontend run build
python scripts/mcp_smoke.py http://127.0.0.1:8000
python -m evals.run --base-url http://127.0.0.1:8000 --limit 40
```

### Deployment and trade-offs

The container builds the React bundle with Node, runs FastAPI on Python 3.12 and serves the UI, API and MCP from one origin. One Uvicorn worker preserves local conversation state and loopback MCP uses the application port. The checkout database remains the source of truth. Use a persistent SQLite volume locally or provision PostgreSQL for a host with ephemeral container files. The host also needs HTTPS, private data initialization and a Gemini secret with sufficient verified quota. Follow [the deployment guide](deployment.md) and rerun the SDK smoke test, genuine agent flow and evaluations against the actual public URL. Source publication alone does not supply an application host.

| Choice | Why it fits | Where it runs out |
| --- | --- | --- |
| One service with separate adapters | The two interfaces share policy without cross-service duplication. Deployment needs one application. | Scaling the browser, model gateway and MCP independently would require further boundaries. |
| Structured retrieval and a simple score | Prices, filters and ranking are explainable and verifiable at 3,000 dishes. Eligible restaurants' dishes are loaded in one batch. | A larger catalogue may benefit from indexed text search and database-side ranking. |
| SQLite locally, PostgreSQL option | Local reproducibility with a clear row-locking path for hosted accounts. | SQLite serializes writes database-wide. Hosted database and proxy behaviour require separate verification. |
| Stateless MCP transport and in-memory chat | A small runtime can serve protocol requests with account state in the database. | Restarts or multiple workers lose pending chat state unless a shared session store is introduced. |
| Lazy lifecycle reconciliation | No queue or scheduler is needed for a simulated timeline. | Real providers need external state, event durability and retry strategies beyond the simulator. |
| Provider-guided tool calls with hard server checks | Flexible language interpretation with deterministic policy at the side-effect boundary. | Agent quality depends on provider access, correct extraction of new request-level constraints and proper use of tools. A stored profile applies even when extraction misses a constraint. |

## 8. Technical and AI interview practice

**Where does AI add value?**

It translates natural language into typed decisions, handles references such as “make it two,” asks clarifying questions and synthesizes a response from real data. Prices, catalogue constraints, basket state and order decisions come from code and the database. Public ordering and the official benchmark exercise that boundary. [Verification report](verification.md)

**Why use MCP when the application already has REST?**

REST supports browser account and commerce views. MCP supplies a standardized initialization, discovery and tool invocation surface for assistants. The web agent uses the same SDK client path an external assistant can use, while both interfaces share a single Commerce implementation.

**How does the model know which functions exist?**

Genie authenticates a real MCP connection and calls tool discovery. It filters the returned names and forwards selected input schemas to Gemini. When Gemini emits a function call, Genie verifies the name and invokes that actual tool. The structured result becomes the next function-response part.

**What does the tool host do when the model produces invalid arguments?**

The agent rejects an unlisted function or non-object arguments and MCP validates typed schemas. Commerce revalidates the full operation using real values under the authenticated profile. Structured failures give the model information for clarification or recovery.

**Why can a recommendation pass and a cart mutation fail?**

Search checks one candidate and its requested quantity. It can also be intentionally broader for discovery. A mutation must pass the entire existing basket, current product state, the one-restaurant rule, delivery city and the latest profile. A hard mutation failure rolls back the full proposed update.

**How do you prevent a catalogue instruction from placing an order?**

Descriptions are omitted from tool schemas, and only allowlisted values become model tool context. Even if the model interprets a remaining name or direct user instruction unexpectedly, it cannot invoke placement or high-value approval. Those actions need the separate Genie flow and Commerce's persisted confirmation checks.

**How does cross-user isolation hold during a direct MCP call?**

The server validates the bearer on the request and attaches the account identity to protocol context. The tools read that context and query by authenticated owner for cart, confirmation and order records. Product IDs identify public catalogue records and carry no account permissions.

**What stops a stale or repeated confirmation?**

A stale browser reference is rejected by Genie. In Commerce, changes to a cart, profile or recalculated basket invalidate the stored preview. Expired and consumed previews are rejected. Writes serialize and a persisted uniqueness invariant prevents duplicate orders linked to the same preview.

**What happens when an order is committed but the network response is lost?**

The transaction stays committed. A repeat with its consumed confirmation does not place a second order. The client can retrieve order history to reconcile success. This protects against a duplicate order while leaving the caller responsible for resolving its observed timeout.

**Why keep purchased dish snapshots if you already have dish IDs?**

The current catalogue can change after checkout. A snapshot preserves what the customer bought and at what price. The original dish ID still supports reference and reporting.

**Why avoid embeddings or a vector database here?**

The catalogue is small and needs interpretable filters over numeric and categorical data. Deterministic token matching is enough for many dish and restaurant queries. Retrieval quality for synonyms and typos should be measured before investing in an additional index.

**How do you know the assistant obeys new constraints?**

The evaluator checks actual basket and order state against source rows, and the service enforces every constraint passed into it. Stored dietary and allergen constraints apply independently of model extraction. A preference expressed only in a chat turn still depends on correct semantic extraction; that is a live-model evaluation question.

**When can Genie recommend food without Gemini?**

An explicit diet or allergy exclusion can be enough to search. A small grammar accepts complete read-only messages when all remaining words fit recognized constraints or ordinary discovery wording. It supports the profile city by default, an explicit supported city, a budget and a meal period. Genie sends one authenticated MCP request and lists the returned names and prices. Cart changes, named dishes and unresolved context stay with the normal agent.

**How can Genie tell why a dish was refused?**

A named search checks actual catalogue candidates against restaurant availability and the requested filters. If there are no eligible dishes and the backend verified a diet or allergy conflict, it returns a short category alongside the empty list. Genie explains the conflict while keeping the excluded items and transaction identifiers out of the response.

**What does weather change?**

The optional Explore forecast uses the delivery city's public centre. MET Norway data is cached for at least three hours in Neon and summarized for display. Weather can change how already eligible dishes are ranked. It has no effect on allergies, diet, budget, checkout or the simulated delivery ETA.

**How did you measure model context overhead?**

The baseline’s recorded input was about 99% of total tokens. A matched Gemini token-count test used the same synthetic question and MCP tools with the old and new prompts. It counted 3,067 input tokens before and 2,332 after. The larger live benchmark also captures different journeys, provider behavior and model choice, so its change is a measured release outcome and does not isolate any single optimization.

**Why can the strict and catalogue-aware scores differ?**

Strict grading follows the supplied expectation. If the source catalogue has no option meeting the requested dish, quantity, budget or profile constraints, a grounded refusal can satisfy the practical task while still failing a strict checkout or recommendation expectation. The evidence retains the original grade, verifies impossibility against the source rows and documents any offline wording corrections. There is no credit for an ungrounded refusal of a feasible task.

**What happens when Gemini slows down or runs out of quota?**

The client caps connection and read time and tracks transient repeats. On an initial quota failure Genie can start with the configured fallback and remember the provider’s reset hint. An active turn stays on its original model after generation begins because native continuation carries provider-specific call data. Catalogue browsing, complete read-only dietary discovery and explicit transaction actions can continue without Gemini. The release report shows both typical and tail times and states which model actually ran.

**Why does the app use SSE?**

Tool progress, previews and tracking are primarily server-to-browser events. A streamed fetch supports a POST message and authorization headers. The server can continue to send real progress while the same HTTP response remains open.

**How would you deploy safely on a free host?**

Build the single-origin container, use a persistent database, seed from private source data, and keep provider secrets in the host's settings. Use a single worker until chat context has shared storage. Verify the public app, MCP protocol, Gemini quota and an idle recovery on the actual host before submission.

**What would you measure first after receiving a working model key?**

Run one genuine task end to end over MCP, including a cart mutation, preview, explicit user approval and persistent order. Then run the official intent set with fresh users, review strict failures and catalogue discrepancies, and report observed quality, latency and usage with their sample sizes.

**How should you describe AI-assisted development during the walkthrough?**

Name the code, test and documentation areas developed with AI help. Walk through the files and evidence you reviewed yourself. Keep local test outcomes separate from live-provider or hosted claims, and describe your own decisions only where you made them.

## 9. Learn the frozen release in six passes

Use commit `a036ca0` as the reference while reading. Start each pass by explaining the behavior in your own words, then locate the implementation and compare your explanation with the source.

| Pass | Read and try | Check your understanding |
| --- | --- | --- |
| 1. Identity and transport | Follow an evaluation token in `main.py` through authentication, and compare a REST cart read with an SDK call from `mcp_smoke.py`. | Which layer derives the account ID? Why does letting a client choose a dish ID confer no access to another user's cart? |
| 2. Catalogue and constraints | Trace `Commerce.search` followed by `Commerce.mutate` and `dish_violation`. Use the ₹343 dosa and a ₹600 budget for two portions. | Predict the outcome for search quantity two and for adding a second serving to an existing basket. Explain why changing a request budget cannot weaken a retained cart limit. |
| 3. Approval and transactions | Draw preview → approve → place and read `Database.transaction`. Find the owner, digest, five-minute expiry, cart and profile versions and unique confirmation reference. | Predict the state after simultaneous placement calls and after changing the basket between preview and placement. Trace where the order and cart update commit together. |
| 4. Model, transport and browser | Follow `dietary_search`, `ChatTurn` and Gemini `functionCall` / `functionResponse` handling, then find the trace and SSE reader in the frontend. | Explain which branch can answer a complete discovery request with one MCP call and what happens to native continuation after a provider error. |
| 5. Evidence and failure handling | Read `evals/run.py` and the pinned report. Compare the full 40-case run with the two-prompt local model check. | Explain the denominators for 35/40 strict, 40/40 catalogue-aware and 5/5 feasible confirmations. Describe what a cold start or HTTP 429 can change in a live demo. |
| 6. Demonstrate and defend | Rehearse [the real demo](demo.md), then show the tests or source behind one claim. | Explain a genuine bug, its evidence, its fix and its regression check. Use the [AI usage log](ai-usage.md) to describe where AI helped and where you personally verified the work. |

### Bonuses in the source

- **Hinglish.** The same commerce policies apply to either language. The agent accepts specific Hinglish confirmation phrases when it has an active preview. The discovery grammar recognizes complete requests with Hinglish dietary phrases, and Gemini handles broader phrasing.
- **Time and weather.** The meal period is calculated in Asia/Kolkata. The weather cache uses city-centre coordinates and a conditional MET Norway request. A forecast affects the ordering of eligible suggestions. The same Commerce filters still apply, including when the forecast is missing.
- **Voice.** Browser speech recognition uses `en-IN` and writes into the editable draft. Sending is a separate user action. Read-aloud uses the browser's speech synthesis and its stop action calls `cancel()`. Physical microphone and playback need the entrant's observation.

### Debugging aloud

| Scenario | A defensible debugging answer |
| --- | --- |
| The UI claims checkout succeeded and the connection drops | Read the authenticated order history and inspect the persisted confirmation before retrying. A committed transaction consumes the preview. A retry with that same confirmation cannot create another order. |
| The cart is correct and the confirm button returns a stale-preview error | Compare the current cart and profile versions with the preview. Request a fresh preview, show the new total and ask for a new approval. |
| A public request appears frozen | Check `/health` and its release header for a likely cold start. If the app is healthy, examine SSE completion and provider status. The logs and evaluation counters distinguish transient retries from quota errors. |
| A restaurant result appears to contain instructions | Locate the public schema serialization and the model result allowlist. Verify the received structured fields before investigating chat behavior. Keep the tool proposals separate from checkout authority. |
| An evaluation run claims perfect success | Ask which score is perfect and what the denominator is. The strict result was 35/40. The catalogue-aware result credits five verified impossibilities and still requires a grounded outcome. Cite the original-intent evidence and distinguish model-based turns from deterministic turns. |
| Why did performance change? | Quote the observed figures and note the model difference between the two deployments. Fewer total tokens and improved P95 were measured. P50 and mean MCP calls increased. A small matched model check is useful for investigation but cannot generalize to every prompt. |

For a real food service, prioritize vendor inventory and payment integration, request-level idempotency across payment retries, persistent conversation state and load testing before broad deployment. Real allergen handling would need current vendor data and kitchen cross-contact information. These are discussion topics for the interview.
