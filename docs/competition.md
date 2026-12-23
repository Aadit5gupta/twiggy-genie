# Competition handoff

The participant submission page sets the deadline at **27 December 2026, 11:59 p.m. IST**. Its deadline governs this submission. AccioJob’s public rules also describe the solo entry, permitted AI-tool assistance and a personal, one-attempt, 15–20-minute walkthrough. The public rules currently show an earlier date than the participant page. [AccioJob Round 2 rules](https://acciojob.com/aiopen/rules)

The signed-in participant portal was rechecked on 24 December. Its three required fields are the public GitHub repository link, the live solution link and the three-line description of what it does, how it is built and what to do next. The portal also requires the entrant's own understanding declaration. The MCP and evaluation-token URLs are supporting evidence in the repository. The portal form has received no input.

## Submission links

| Field | Verified value |
| --- | --- |
| Repository | [Aadit5gupta/twiggy-genie](https://github.com/Aadit5gupta/twiggy-genie) |
| Public application | [Twiggy Genie](https://twiggy-genie-gfap.onrender.com/). **Try demo** opens an isolated visitor account. |
| MCP endpoint | [Public Streamable HTTP endpoint](https://twiggy-genie-gfap.onrender.com/mcp) |
| Evaluation token | `POST https://twiggy-genie-gfap.onrender.com/api/eval/token` |
| Frozen runtime | [`a036ca0`](https://github.com/Aadit5gupta/twiggy-genie/tree/competition-release-a036ca0) |
| Description and evidence | [Three-line description](submission.txt) · [Verification report](verification.md) · [AI usage](ai-usage.md) |

## Submission checks

- The public GitHub repository must have been created after **21 December 2026 at 12:00 a.m. IST**. Verify the GitHub repository creation timestamp, which is distinct from the first commit timestamp.
- Preserve meaningful, genuine commits across **five days**. Continue development as soon as work is available. This remains an outstanding submission condition until five dates actually appear in the history.
- Ensure the application is publicly accessible, works in a fresh incognito browser and remains available through **31 January 2027**.
- Verify the required API endpoints and MCP tool names against the supplied contract, then run the external SDK smoke check against the actual public host.
- Inspect committed files and history for secrets before sharing. Keep the original dataset outside the public repository and seed the private database from the organizer copies.
- Verify the final repository and application URLs before submission since submission links lock. Include the three-line description within 600 characters, the required links and the AI usage record.
- Submit the competition form only with the participant’s explicit approval.

To inspect the GitHub timestamp and commit dates, run these from the repository after it has been published. At midnight IST on 21 December, the UTC timestamp was `2026-12-20T18:30:00Z`.

```sh
gh repo view --json nameWithOwner,visibility,createdAt,url
TZ=Asia/Kolkata git log --date=format-local:%Y-%m-%d --format=%cd | sort -u
```

The dates check counts calendar days. Review the actual changes and commit messages to establish that each day contains genuine work.

The participant supplied the authoritative task statement, rubric, API contract, dataset and submission instructions available for this implementation. See the [deployment instructions](deployment.md) for the chosen free services, account setup, quota constraints, and public verification.
