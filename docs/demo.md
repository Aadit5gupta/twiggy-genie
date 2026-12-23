# Three-minute walkthrough

Start with the [public application](https://twiggy-genie-gfap.onrender.com/) in a fresh Incognito window. Create a disposable account for this walkthrough. In the profile, save Bengaluru, a synthetic address, vegetarian diet, a peanut allergy and a ₹750 default budget. Leave coordinates blank for the Bengaluru city-centre ETA. Start with an empty cart. **Try demo** is suitable for discovery and a single serving. Its default ₹500 budget blocks the two-serving basket below.

| Time | Show |
| --- | --- |
| 0:00–0:25 | Open the profile and point out diet, allergy and ₹750 budget. Start a new conversation. |
| 0:25–0:55 | Ask “Order a Mysore Masala Dosa from Chaat Hub 1 under ₹750 and within 45 minutes. I’m vegetarian and allergic to peanuts.” Open **MCP activity**, expand one tool result and show the cart and preview. |
| 0:55–1:20 | Say “Make it two.” The recommended item D0001 costs ₹343 per portion, so two total ₹686 and the original constraints still apply. |
| 1:20–1:45 | Ask “Could I add Lemon Rice from Chaat Hub 1? Keep my peanut allergy and ₹750 maximum.” Each Lemon Rice variant at that restaurant lists peanut. Show that the cart remains at two portions, then request a fresh preview if needed. |
| 1:45–2:10 | Review the exact basket and delivery details and confirm. Open the stored order and show its tracked state. |
| 2:10–2:40 | Run the external SDK smoke script against the same host. It obtains a separate user token, discovers the mandatory tools, checks two rejected cart attempts and verifies simulated placement, tracking and confirmation reuse rejection. |
| 2:40–3:00 | Show the generated evaluation report. Point out the number of successful model-driven cases and any infrastructure or catalogue failures exactly as measured. |

Open the saved [fixed-revision report](../evals/results/render-a036ca0-summary.json) during the walkthrough. The full benchmark is a separate reproduction step because it runs all 40 intents and uses live model quota.

```sh
python scripts/mcp_smoke.py https://twiggy-genie-gfap.onrender.com --timeout 120
python -m evals.run --base-url https://twiggy-genie-gfap.onrender.com --revision a036ca050e75cac14c09651dac4e673d3efeb3bc --limit 40 --interval 8 --declared-free-tier
```

Use actual output from the current application. When provider access is unavailable, ask “Find me a vegetarian dinner without dairy under ₹400” to show the read-only MCP discovery path. The standalone SDK ordering flow can then demonstrate authentication, catalogue enforcement and confirmation. If the free service has been idle, allow it to wake and check `/health` before entering the demo.

The 24 December rehearsal on public revision `a036ca0` reached the ₹343 first preview, changed the basket to ₹686, and explained the peanut conflict without changing the cart. A fresh review and explicit confirmation created exactly one order. Tracking and owner cancellation both passed. The three Gemini turns took 7.91, 5.04 and 5.36 seconds in this rehearsal.

For the longer official walkthrough, be ready to explain how a fresh evaluation token maps to an isolated user, why catalogue descriptions stay out of model context, and how changing the cart or profile makes the previous preview unusable.

## Physical voice check

Open the public app in Chrome and choose **Try demo**. Click **Dictate message**, allow microphone access if prompted, and say “Find a vegetarian meal without dairy under 400 rupees.” Edit one word in the draft, then press **Send**. On the response, select **Read response aloud**. While it is audible, select **Stop reading**. Record the browser and whether the draft was editable, the response audible and stop effective. Automated voice-button tests and this physical check provide different evidence.
