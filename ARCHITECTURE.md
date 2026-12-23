# Twiggy Genie architecture

Twiggy Genie separates natural-language interpretation, protocol transport and commerce decisions. Genie translates chat into typed tool calls. The commerce service makes the final decisions about ownership, catalogue constraints and transactions.

```mermaid
flowchart TD
    Browser[Genie web app] -->|Authenticated SSE chat| Agent[Genie orchestration]
    Browser -->|Account and order views| REST[Commerce REST]
    Agent -->|Native function calling| Gemini[Gemini]
    Agent -->|MCP SDK client with caller bearer| MCP[Streamable HTTP /mcp]
    External[External MCP client] -->|Caller bearer| MCP
    MCP --> Commerce[Commerce service]
    REST --> Commerce
    Commerce --> Policy[Constraints and transaction policy]
    Policy --> DB[(Commerce database)]
    Commerce --> Simulator[Order lifecycle simulator]
    Simulator --> DB
```

## Identity and transport

The backend stores independent user profiles, per-user carts, order previews and orders. The evaluation-token endpoint creates a fresh account and cart for each valid request. The only authority to act for an account comes from the bearer token validated by the backend. Genie forwards the caller's bearer token when initializing its own MCP SDK session. External MCP clients use the same endpoint and tool schemas. The MCP transport uses stateless HTTP with JSON responses and authenticates each protocol request.

REST and MCP share SQLAlchemy-backed commerce operations. SQLite is the local default. The database layer also accepts PostgreSQL connection URLs and uses a per-user row lock for PostgreSQL writes. SQLite write transactions start with `BEGIN IMMEDIATE` to serialize competing writes. A unique order-to-confirmation relationship is an additional duplicate-order invariant.

## Catalogue and cart state

The organizer JSON files seed restaurant and dish tables on an empty database. Their primary keys remain the published identifiers. The audit compares JSON against the CSV files by ID before use. DB records retain catalogue descriptions for seed fidelity. Model context uses allowlisted tool fields, which exclude those descriptions.

Search evaluates hard filters against catalogued dishes before ranking them. The rules use the profile and per-request constraints to gate diet, Jain eligibility, recorded allergens, price, quantity, availability and simulated delivery estimates. The score weights text relevance at 45%, dish rating at 20%, restaurant rating at 15%, ETA at 12% and price at 8%, with stable ID tie-breaks. The cart supports one restaurant and stores the current constraint set. Mutations increment its version. Integer rupee amounts come from the catalogue and the simulator adds zero fees. The `is_open` flag is authoritative and `open_hours` is catalogue display metadata. This keeps availability deterministic for evaluation, including overnight schedules.

## Preview and simulated ordering

The transaction boundary is a five-minute preview tied to the authenticated account and its cart and profile snapshots. A placement request must reference the pending preview. A basket above ₹2,000 needs an additional approval step. Placement creates the order and snapshots the individual line items. The order and its lifecycle events belong to the authenticated account.

Status progression uses stored timestamps and persists events when fetched, which allows reconciliation after a restart. Relative to placement, orders become accepted at 12 seconds, preparing at 25 seconds, out for delivery at 65 seconds and delivered at 115 seconds. Cancellation is available until delivery starts. The authenticated tracking SSE endpoint sends current state on reconnect and polls for changes every two seconds. The delivery estimate uses the maximum dish preparation time and adds four minutes of handling plus the ceiling of travel at 28 km/h over a road-distance proxy of 1.2 times Haversine distance. Evaluation profiles that only identify a city use the simulation's city-centre coordinates. The ETA uses profile delivery coordinates when both latitude and longitude are available.

## Agent state

The agent discovers tools through the authenticated MCP session and passes a bounded subset of their JSON Schemas to Gemini. It validates returned tool names before dispatch and returns structured tool results to the model. A separate application path handles explicit approval, placement and cancellation. Genie streams state, tool events, previews and final responses over SSE. The tool events reflect actual calls and model usage comes from provider responses.

The browser keeps conversation history for navigation. The API keeps short-lived model context and pending UI actions in memory, keyed by account and conversation ID, with per-conversation serialization. Database-backed carts and orders survive a process restart. Pending chat actions and model context may need to be recreated after a restart or worker change, so deployment should use one application worker unless shared session storage is introduced.

## Search and model transport

Commerce loads the selected city's restaurant rows, filters candidate restaurants, and loads their dishes in one batched query before policy checks and ranking. The Explore page's time-of-day endpoint chooses an IST meal period and applies a small set of dish-name terms through the same search, budget, availability, diet, and allergy checks. Its visible suggestions come from the catalogue.

The lifespan owns one HTTP client for Gemini. Genie keeps the MCP validation schema and removes schema titles and defaults from the model's copy. The model sees two grounded dish matches per restaurant, with only fields needed to choose or explain a dish. The browser still gets the commerce result. Identical catalogue reads within one turn reuse their result until the basket changes. A selected dish carries forward the stricter constraints of searches that found it. The Commerce service independently enforces them against the full basket. Successful previews normally end the model turn and return a server-calculated summary. A declined approval or failed model turn clears the chat approval without changing the cart. REST mutations are bounded to 32 KiB based on the received body, and the MCP SDK enforces its own message limit.

The deployed service configures Gemini 3.5 Flash-Lite as primary and Gemini 3.1 Flash-Lite as fallback. If quota blocks the first generation, Genie can retry on the fallback. A process-local cooldown uses the provider's reset hint when available, so subsequent new turns can start on an available model. Once generation succeeds, the turn stays with that model to preserve native function-call continuations. The initial provider request has a 13-second read timeout, with a 16-second read timeout on retry and four seconds for connection establishment. One retry is allowed for a transient connection or read failure, within the overall turn budget. Completion events record model, requests, quota responses, provider retries, transport retries and token usage. The benchmark verifies the Render commit via the health response header before recording cases.

Complete, read-only diet or allergy requests can use one authenticated MCP search without starting Gemini. The route accepts a constrained vocabulary for diet, allergy exclusions, city, meal period, cuisine and budget. Ambiguous alternatives, named items, cart actions and unresolved content go through the usual agent. Recommendations and empty-result explanations come from the filtered catalogue response. A named search can return an aggregate diet or allergy conflict after other filters pass. The agent explains that verified conflict without exposing excluded dishes or changing the basket.

The Explore view can request optional weather context for the profile city. The backend sends fixed city-centre coordinates to MET Norway. A shared six-city database cache respects provider expiry and the minimum three-hour refresh window across Render restarts. The app uses the forecast as a ranking preference among already eligible suggestions. If weather is unavailable, the usual meal-period suggestions remain available.

The browser keeps conversation and live cart side by side on desktop and exposes the cart as a drawer on narrow screens. The chat renders an expandable summary and a per-call view from the SSE tool events. It applies a second field filter before showing technical details. When a user selects a grounded recommendation, the add action sends its associated hard constraints to Commerce so it can validate the entire proposed basket.
