# Three-minute walkthrough

Use the live application when remote smoke checks pass. For local rehearsal, sign up with a new account, open the profile and save Bengaluru, a synthetic address, vegetarian diet, a peanut allergy and a ₹750 default budget. Leave coordinates blank for the Bengaluru city-centre ETA. Start with an empty cart.

| Time | Show |
| --- | --- |
| 0:00–0:25 | Open the profile and point out diet, allergy and ₹750 budget. Start a new conversation. |
| 0:25–0:55 | Ask “Order a Mysore Masala Dosa from Chaat Hub 1 under ₹750 and within 45 minutes. I’m vegetarian and allergic to peanuts.” Expand a real search or add tool event and show the cart and preview. |
| 0:55–1:20 | Say “Make it two.” The recommended item D0001 costs ₹343 per portion, so two total ₹686 and the original constraints still apply. |
| 1:20–1:45 | Ask “Could I add Lemon Rice from Chaat Hub 1? Keep my peanut allergy and ₹750 maximum.” Each Lemon Rice variant at that restaurant lists peanut. Show that the cart remains at two portions, then request a fresh preview if needed. |
| 1:45–2:10 | Review the exact basket and delivery details and confirm. Open the stored order and show its tracked state. |
| 2:10–2:40 | Run the external SDK smoke script against the same host. It obtains a separate user token, discovers the mandatory tools, checks two rejected cart attempts and verifies simulated placement, tracking and confirmation reuse rejection. |
| 2:40–3:00 | Show the generated evaluation report. Point out the number of successful model-driven cases and any infrastructure or catalogue failures exactly as measured. |

```sh
python scripts/mcp_smoke.py http://127.0.0.1:8000
python evals/run.py --base-url http://127.0.0.1:8000 --limit 40
```

Use actual output from the current application. When provider access is unavailable, the standalone MCP ordering flow still demonstrates authentication, catalogue enforcement and confirmation. Report natural-language evaluation as blocked until real provider calls succeed.

For the longer official walkthrough, be ready to explain how a fresh evaluation token maps to an isolated user, why catalogue descriptions stay out of model context, and how changing the cart or profile makes the previous preview unusable.
