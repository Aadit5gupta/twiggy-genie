# Deployment

The Docker image builds the React frontend and serves it from the same FastAPI origin as REST, chat SSE and MCP. The container uses Python 3.12, Node.js 24 at build time and one Uvicorn process at runtime. The provider can set `PORT`. The default is `8000`. The container sets Genie's MCP URL to the corresponding loopback port unless `GENIE_MCP_URL` is supplied.

## Local container

From the source checkout, point `DATA_DIR` to an absolute directory containing the organizer-provided `restaurants.json` and `dishes.json`. Grant the container read access when mounting data files with restrictive filesystem permissions. The image runs as UID 10001.

```sh
docker build -t twiggy-genie .
docker volume create twiggy-state
docker run --rm -p 127.0.0.1:8000:8000 \
  -e TWIGGY_DATA_DIR=/catalogue \
  -e GEMINI_API_KEY \
  --mount "type=bind,src=$DATA_DIR,dst=/catalogue,readonly" \
  --mount type=volume,src=twiggy-state,dst=/app/state \
  twiggy-genie
```

SQLite lives under `/app/state`. The named volume preserves carts and orders across container restarts. Set `GEMINI_API_KEY` in your local environment if using chat.

## Selected ₹0 hosting and model

| Component | Selected plan | Published limits and trade-offs |
| --- | --- | --- |
| Frontend, REST, chat SSE and MCP | One Render Hobby **Free** Docker web service in Singapore | Free Docker hosting has managed TLS and requires no card. The workspace shares 750 free instance hours each month, enough for one instance through a 31-day month within the workspace quota. The service sleeps after 15 idle minutes and takes about a minute to wake. The filesystem is ephemeral. Render documents SSE support and a 100-minute HTTP response limit. Check bandwidth and build-minute allocations in the workspace. Without a payment method, quota exhaustion can suspend the service or block builds. [Render Docker hosting](https://render.com/hosting/docker) · [Free service limits](https://render.com/docs/free) · [SSE on Render](https://render.com/articles/sse-vs-websockets-llm-streaming) |
| Persistent PostgreSQL | Neon **Free**, AWS Singapore | No card or trial expiry. Per project, 1 GB storage, 100 compute-unit hours per month and 5 GB public network transfer per month. Compute suspends after five idle minutes and normally resumes in a few hundred milliseconds, retaining data and the database address. Quota exhaustion can suspend compute until the next billing period. [Neon pricing](https://neon.com/pricing) · [Plan limits](https://neon.com/docs/introduction/plans) · [Neon regions](https://neon.com/docs/introduction/regions) |
| Native function calling | Gemini Developer API **Free Tier**, `gemini-3.5-flash-lite` | Listed free for input and output, with native function calling. Free projects do not need a billing account. Active requests-per-minute, tokens-per-minute and requests-per-day limits depend on model and project. Confirm the actual project limits before running the 40-intent evaluation: one chat turn can make multiple provider requests. [Model capabilities](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [Pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) · [Billing and tiers](https://aistudio.google.com/docs/billing) · [Live limits](https://aistudio.google.com/rate-limit) |

The Singapore service and database reduce network distance for the India-focused evaluation. A free Render Postgres instance expires after 30 days, shorter than the required service window when provisioned in December. Koyeb and Northflank currently require payment-method verification. Back4app’s own tests report that its free deployment URL expires after 60 minutes. Cloudflare Quick Tunnels use changing URLs and omit SSE, making them unsuitable for the locked submission URL. [Render regions](https://render.com/docs/regions) · [Render Free Postgres limits](https://render.com/docs/free#free-postgres) · [Koyeb billing](https://www.koyeb.com/docs/faqs/pricing) · [Northflank billing](https://northflank.com/pricing) · [Back4app free URL limits](https://www.back4app.com/blog/deploy-node-app-dockerfile-back4app) · [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

## Set up the accounts and secrets

1. In the Neon Console, sign up, keep the **Free** plan and create a dedicated `twiggy-genie` project in **AWS Asia Pacific (Singapore)**. Open **Connect**, select the primary branch, app database and project role, and turn **Connection pooling** off to copy the direct PostgreSQL URL for initial seeding. Preserve the TLS options. Use a dedicated project role with the permissions needed for startup and commerce writes. [Neon Console](https://console.neon.tech/) · [Connection setup](https://neon.com/docs/connect/connect-from-any-app)
2. With Python dependencies installed in the local workspace, set `TWIGGY_DATA_DIR` to the directory of the private seed files and enter the direct Neon URL as a shell secret. Run the schema and seed command below. This leaves the original JSON and CSV files outside the public repository and image. A boot against the seeded database can reuse the catalogue.
3. Sign in to Google AI Studio. Open **Projects**, select the dedicated project with billing tier **Free**, or use the default Free project created when accepting the terms as a new user. In **API Keys** choose **Create API key** for that project. New keys are API authorization keys. If AI Studio requests project verification, select **Verify project** and scan its QR code on a supported physical phone. Leave billing disabled. Copy the key to the backend environment variable `GEMINI_API_KEY`; keep it out of Git, chat and browser code. Inspect the project’s live Gemini limits before evaluation. [AI Studio Projects](https://aistudio.google.com/projects) · [API key dashboard](https://aistudio.google.com/api-keys) · [API key instructions](https://aistudio.google.com/docs/api-key) · [Mobile verification](https://aistudio.google.com/docs/verification)
4. Sign up at Render using GitHub. In the **Hobby** workspace, select **New → Web Service → Git Provider** and grant access to the Twiggy repository. Select its deployment branch, **Docker**, **Singapore**, and the **Free** instance type. Leave the Dockerfile and context at repository root and select `/health` for the health check in **Advanced**. Choose the service name carefully because its included `onrender.com` address is the submission origin. Keep the workspace on free compute without a payment method. [Render Dashboard](https://dashboard.render.com/) · [Web Service setup](https://render.com/docs/web-services)
5. In the service’s **Environment**, set `DATABASE_URL` to the Neon connection string for the same seeded database, `GEMINI_API_KEY` to the key from the Free project, and `GEMINI_MODEL=gemini-3.5-flash-lite`. The application keeps one worker and uses the container's loopback MCP address derived from Render’s `PORT`. A browser-origin MCP integration may need an explicit deployment origin policy. The server reads `TWIGGY_MCP_ORIGINS` for MCP requests that send an Origin header.

The repository also includes a `render.yaml` for **New → Blueprint**. The Blueprint selects Free Docker and prompts for the two secrets on initial setup. Seed Neon first, and review the plan and region before applying it. [Render Blueprints](https://render.com/docs/blueprint-spec)

The supplied shell is Zsh. The following seed command prompts without echoing the database URL. Run it with the project’s Python environment activated.

```zsh
read -rs 'DATABASE_URL?Neon direct connection URL: '
echo
export DATABASE_URL
export TWIGGY_DATA_DIR=/absolute/path/to/organizer/files
python -c 'from backend.database import Database; Database().initialize()'
unset DATABASE_URL
```

Alternatively, use the ignored local `.env` with `DATABASE_URL` and `GEMINI_API_KEY`. The preflight command checks access without printing credentials. Seed Neon before creating the Render service, then put those values in Render’s secret fields.

```sh
python -m scripts.deployment_preflight --gemini --seed
```

Gemini’s unpaid API terms restrict chat use to eligible adult users in supported regions and require paid service for API clients made available to users in the EEA, UK or Switzerland. India is supported. Use only synthetic details in the public competition demo and prevent personal, sensitive or confidential input from reaching the unpaid API. Review the audience and deployment controls before enabling model-assisted chat on an unrestricted public URL. The commerce simulator and MCP protocol do not require a model provider. [Gemini terms](https://aistudio.google.com/docs/terms) · [Supported regions](https://aistudio.google.com/docs/available-regions)

GroqCloud Free with `openai/gpt-oss-20b` is a fallback to evaluate if Gemini access or deployment terms prevent launch. It would require a Groq adapter and model checks before use. Groq publishes 100 requests/day, 10 requests/minute, 8K tokens/minute and 200K tokens/day for that model on Free. These quotas can require running evaluations in batches. Obtain a key using **Create API Key** in the Groq console and keep the account on its Free tier. [Groq account and API setup](https://console.groq.com/docs/quickstart) · [Free limits](https://console.groq.com/docs/rate-limits) · [Tool calling](https://console.groq.com/docs/tool-use/overview) · [Groq Services Agreement](https://console.groq.com/docs/legal/services-agreement)

## Verify the deployed URL

1. From a separate network or machine, run the SDK smoke script against the final `https://…onrender.com` origin. It requests an evaluation token, initializes authenticated MCP, discovers mandatory tools and verifies the order flow.
2. In a fresh incognito session, open that origin. Check first load, synthetic signup/login, a genuine Gemini turn, real SSE tool events, preview, explicit confirmation and delivered order tracking. Open the repository in a separate incognito tab to verify public access.
3. Repeat the first request after at least 15 idle minutes, starting with a cold service. Record time to a valid response and confirm that the evaluator’s timeout can accommodate it. Verify that order state survives a service restart.
4. Record the actual repository, application, MCP and evaluation-token URLs. Keep the same origin available through 31 January 2027 and check free compute, database and model quotas. The submission links lock after submission.

```sh
python scripts/mcp_smoke.py https://your-service.onrender.com --timeout 120
python -m evals.agent_smoke --base-url https://your-service.onrender.com
python -m evals.run --base-url https://your-service.onrender.com --limit 40 --interval 20 --resume
```

Choose the batch interval from actual Gemini project quotas. A single journey can require several Gemini calls. Use case IDs and checkpointed reports if the full run needs multiple quota windows.

The GitHub Actions source checks run dataset-independent Python tests and build the frontend. Run the full integration suite and the SDK smoke check in an environment that has the organizer data.

## Active deployment

- Public application and REST API: [https://twiggy-genie-gfap.onrender.com](https://twiggy-genie-gfap.onrender.com/).
- MCP endpoint: `https://twiggy-genie-gfap.onrender.com/mcp`.
- Evaluation token: `POST https://twiggy-genie-gfap.onrender.com/api/eval/token`.
- Render: Free Docker web service in Singapore. Runtime revision `a036ca0` returns its full SHA in the `X-Twiggy-Revision` health header. The annotated `verified-eef2205` tag and its corresponding Render deploy are the rollback point. Each runtime benchmark links to its own revision.
- Neon: the linked Singapore project contains 120 restaurants and 3,000 dishes. A simulated order written by Render was independently read from Neon through a separate application process.
- Public verification passed in Chrome Incognito and over the authenticated SDK. The English checkout, clarification and Hinglish journeys passed with live Gemini.

On 23 December, the first health probe after more than eight hours since the last recorded test request returned valid application JSON in 23.13 seconds. This is one observed first-request time. Free-host wake-up time can vary.

Gemini 3.1 Flash-Lite is the configured Free-tier fallback. A pre-generation quota error can switch the current turn to it, and provider reset hints inform routing on subsequent turns. The agent stays with one model once a turn has generated content, preserving native function-call history. On 23 December, the Twiggy project’s AI Studio panel listed **15 requests/minute, 250,000 input tokens/minute and 500 requests/day** for each of Gemini 3.5 Flash-Lite and Gemini 3.1 Flash-Lite. Usage shown in the 28-day view is peak usage. Use the current view for consumed quota and allow for dashboard delay. [Gemini rate limits](https://aistudio.google.com/docs/rate-limits) · [Project quota panel](https://aistudio.google.com/rate-limit)

Revision `eef2205` recovered in 30.54 seconds after 16 minutes of quiet from the test client. Two initial requests returned HTTP 502. An independent Neon query found the newly placed public audit order, the city weather cache and a database size of about 9.4 MB. Gemini reported the primary project's 500-request daily limit during the 23 December probe. The fallback accepted the probe. Provider dashboard counters are the source for live remaining capacity, and free services can be suspended when workspace, database, or model usage reaches its quota. The published limits support the intended service window under the current deployment shape and limited traffic. [Render Free service limits](https://render.com/docs/free) · [Neon Free plan limits](https://neon.com/docs/introduction/plans) · [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)

On 24 December, the first health request from the test client after the overnight gap returned HTTP 200 and the pinned `a036ca0` SHA in **23.61 seconds**. The same synthetic cancelled order remained accessible to its owner. [Final runtime evidence](../evals/results/render-a036ca0-summary.json)

Weather-aware meal suggestions use the public MET Norway API without an API key. The application identifies itself, caches data in Neon, refreshes each supported city at most once every three hours or later if the provider specifies it, and displays attribution with the forecast. Weather failures fall back to IST meal suggestions. [MET Norway terms](https://api.met.no/doc/TermsOfService) · [Locationforecast product limits](https://api.met.no/weatherapi/locationforecast/2.0/documentation)

For the 31 January 2027 service window, a single continuously running Render instance would use 744 of 750 workspace hours in January. Other free services, outbound bandwidth or builds share workspace allowances. Neon Free includes 100 CU-hours, 1 GB of storage and 5 GB of transfer, with scale-to-zero after five idle minutes. Leave automatic sleep and scale-to-zero enabled. Gemini daily quotas reset at midnight Pacific time. The application can use catalogue and checkout tools when model quota is unavailable, and complete dietary discovery requires no provider calls. The fixed public URL and the deployed revision are verified now. Future uptime depends on actual usage and provider availability. [Render limits](https://render.com/docs/free) · [Neon limits](https://neon.com/docs/introduction/plans) · [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)

If the application starts failing, inspect the Render deploy and health status, Neon usage and the model quota panel before changing provider settings. For a runtime defect, open the Render deploy list and use **Rollback** on `eef2205`, then verify that `/health` reports that SHA and rerun the public MCP smoke test. The source tag `verified-eef2205` points at the same commit.

### Operating checklist through 31 January 2027

- The 24 December dashboards showed Render Hobby using **3.83/750 free instance hours**, **28 MB bandwidth** and **one pipeline minute**, with **$0.00** displayed. The Neon project showed Free plan usage of **0.81 CU-hours**, **34.27 MB storage** and **18.47 MB network transfer**. These are point-in-time workspace and project readings.
- Keep the existing free Render service and Neon database active at the submitted origin. When checking readiness after a quiet period, allow for a cold start and verify the exact `X-Twiggy-Revision` header. Use `a036ca0` as the known-good release when recovering from a future deployment.
- In Render's workspace view, check instance hours, outbound bandwidth and build minutes. In Neon's project view, check compute hours, storage and transfer. Review provider limits before any account changes and retain scale-to-zero. [Render Free limits](https://render.com/docs/free) · [Neon Free limits](https://neon.com/docs/introduction/plans)
- Check the Twiggy Gemini project's live quotas before a model-heavy demo. In the 24 December one-day view, AI Studio showed 325/500 peak daily requests for Gemini 3.5 Flash-Lite and 8/500 for Gemini 3.1 Flash-Lite. Both models had 15 requests/minute and 250,000 input tokens/minute limits. This view reports peak usage and can lag by up to 15 minutes. [Project rate limits](https://aistudio.google.com/rate-limit) · [Quota interpretation](https://aistudio.google.com/docs/rate-limits)
- If Gemini is rate-limited, use read-only dietary discovery, catalogue browsing or the authenticated MCP checkout demo while quota recovers. If persistence or ownership fails, stop the demo and inspect the service and database before placing another simulated order. Use the pinned benchmark report for historical performance.
