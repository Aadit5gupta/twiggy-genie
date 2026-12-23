# Security

Twiggy Genie simulates orders. The service treats callers, model arguments and all catalogue strings as untrusted. Protection against unauthorized transactions depends on authenticated ownership checks and database-backed state.

## Authentication and ownership

- Registration and login use Argon2 password hashes. Normal bearer tokens expire after seven days and evaluation bearer tokens expire after one day. Random bearer values are issued to the client, while their digests are stored on the server. Logout removes the token record.
- Each evaluation request creates an independent user and cart. Authentication resolves a user from the bearer token for both REST and MCP. Cart, confirmation and order queries check that authenticated owner.
- One-minute, per-IP application limits cap registrations at 12, login attempts at 30 and evaluation-token requests at 120. These counters are process-local and reset on restart. MCP requests that send an Origin header must have a matching configured origin.
- Registration profiles can contain a delivery address. Use synthetic addresses in competition demonstrations and evaluations. Keep credentials in provider secrets and serve a public application over HTTPS.

## Catalogue and model boundaries

- Structured commerce output omits restaurant descriptions. Genie's allowlist strips unrelated fields, confirmation IDs and approval IDs before sending tool responses to the model. It also removes address fields from tool data sent to the model. Users' free-text chat goes to the configured model provider and may include personal details they type directly.
- Catalogue searches and mutations enforce dietary eligibility and declared allergen tags. Request-level exclusions can only tighten profile exclusions. Unknown allergy terms fail closed because the dataset cannot verify them. The simulator can check listed tags only. It cannot determine kitchen cross-contact or actual food safety.
- Price and quantity checks use stored catalogue prices, the full basket, the user's budget ceiling and validated quantities. A cart can hold dishes from one restaurant. Checkout checks that the restaurant is still marked open and serves the user's city. The user can deliberately change a default budget in their profile. An explicit basket limit remains in force until that basket is cleared or completed.
- The model can propose basket actions and previews. Genie handles order commitment, high-value approval and cancellation through explicit application actions scoped to the pending conversation.
- Complete dietary-discovery messages can run a read-only search without Gemini. Confirmed conflict messages for named dishes disclose policy categories only. The incompatible dishes, their records and account identifiers are omitted from that result.
- Current-turn searches carry their hard constraints into add, update and replacement calls for the selected candidate. Diet restrictions and allergen exclusions accumulate. The lowest total budget and strongest applicable ETA or spice bounds survive a broader later search. MCP and Commerce still validate the complete basket independently.

## Confirmation and concurrency

1. Preview revalidates the basket and persists a digest of the random confirmation ID. The record binds the user, cart version, item quantities and prices, total, address, profile version and expiry.
2. A basket above ₹2,000 requires an additional approval ID attached to the same confirmation. The client must then submit both IDs for placement.
3. Placement checks ownership, expiry, consumed state, the cart and profile versions, and the complete recalculated snapshot. It consumes the confirmation and creates the order, line items and initial event within one transaction.
4. SQLite serializes writers with an immediate transaction. On PostgreSQL, a user-row lock serializes user-scoped writes. The order-to-confirmation uniqueness constraint prevents reuse in persisted orders.

Genie waits for a new explicit acknowledgement of the current preview. An external MCP client can independently request a preview and present its confirmation ID. This proves possession of that authenticated preview, with human approval dependent on the external client's own interface. The simulated protocol cannot attest to the presence of a person operating that client.

## Evidence and residual limits

Use the backend test suite and `python scripts/mcp_smoke.py PUBLIC_ORIGIN --audit --wait-for-expiry` for public protocol checks. The extended audit uses isolated test identities and checks anonymous and invalid bearer rejection, cross-account cart and order access, malformed inputs, retained budgets, unavailable restaurants and menu descriptions. It also checks separate high-value approval, stale and expired previews, and that simultaneous placement requests create one order. Chat state and the model cooldown are process-local. Orders and transaction approval enforcement come from the database.

Recommendation cards carry the search's hard food and spending constraints to the basket mutation. Commerce revalidates the authenticated user and entire proposed basket. Expanded tool traces show a bounded, filtered representation of the tool event. Session and approval IDs, addresses, coordinates and descriptions are filtered before display.

On the final public revision, all eight flagged source descriptions stayed out of menu and search results. Two additional instruction-like test strings were excluded in an isolated local fixture. The public checkout audit verified that simultaneous placement produced one order, and a separate Neon read confirmed the persisted order and cancellation. [Release evidence](evals/results/render-a036ca0-summary.json)

Public clients have permission to create isolated simulated evaluation users. For a public deployment, enforce request body size and model-use quotas at the network boundary and verify that trusted proxy settings preserve real client IPs for rate limits. Deployment owners must set logging and retention appropriate to the environment.

Optional forecast requests use published city centres. User addresses, profile coordinates, account tokens and individual filters stay within Twiggy. The forecast changes presentation ranking after commerce policy checks and carries no authority to change a cart or order.
