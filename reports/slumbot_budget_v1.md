# Slumbot pre-run budget

The [completed evaluation](openai_competitive_v1.md) includes these 50 hands as session one of the [combined dataset](../runs/openai-competitive-v1/). Figures below document the original budget decision. The local formula omitted the cache-write premium. See the [final cost reconciliation](openai_competitive_v1.md#api-costs) for the observed credit decrease and revised estimate.

**The runner estimated $1.481894 for the first 50 live hands.** The revised benchmark has 100 sessions of 50 hands (5,000 total). Each deal starts at 200 BB. The model sees every earlier public hand in its session. Session two starts with empty history.

| Pilot measurement | Observed |
| --- | ---: |
| Verified settlements | 50 (25 button, 25 big blind) |
| Decisions / attempts | 129 / 129 |
| Decisions per hand | 2.58 |
| Input tokens / cached | 711,562 / 0 |
| Output tokens / reasoning included | 5,877 / 4,488 |
| Input / output cost | $1.423124 / $0.058770 |
| Hands 1–25 / 26–50 | $0.442914 / $1.038980 |
| Cost per hand | $0.02963788 |
| Mean API latency | 2.33 seconds |
| Elapsed time | 8 minutes 25 seconds |

## Budget decision

The pilot counts once. At the observed rate, 99 further sessions cost **$146.707506** and take about **13 hours 52 minutes**. The full 5,000 hands project to **$148.189400**. With a 5% retry allowance that becomes **$155.598870**. This extrapolates one session. Future hand length, decisions, caching, latency and billing can change the result.

The session length changed while the original process was active. The stop took effect after 62 completed hands with a model request in flight on hand 63. Hands 51–62 used the old history and cost **$0.672114** over 27 additional decisions. The interrupted request has unknown billing and a **$0.119418** local reservation. Total known metered usage was **$2.154008**. After allowing for both the extra play and reservation, the projected allocation is **$156.390402**, leaving **$58.609598** under the $215 ceiling. This covers the revised target. Forecasting and eligibility used costs and hand order before any win-rate review.

## Verify the budget checkpoint

Follow the [full replay instructions](openai_competitive_v1.md#reproduction). Session one covers hand IDs 1–50. Its decision IDs start with `s1-`. The 129 successful decisions for that session total $1.481894. The continuation began with a fresh server session and empty model history at hand 51.

The [excluded archive](../runs/openai-competitive-v1/excluded/) preserves the initial plan, excess attempts and interrupted request. Its hand numbers refer to the original session. Keep these rows out of the scoring input.

## Original preflight · December 28, 2026

The account owner confirmed **$241.21 available** and expiry on **January 6, 2027**. The $250 grant less the reported balance implies $8.79 in usage. Replaying the saved journals gives $0.180598 for 100 technical decisions and $8.412450 for 5,000 strategic decisions, including their pilots once. The $0.196952 difference may reflect earlier technical testing. Its attribution is unverified. The available balance already reflects it.

Set **$215** as the cumulative Slumbot run limit including eligible pilot costs. This leaves **$26.21** for billing differences and other usage. Standard [GPT-6.2 Sol rates](https://developers.openai.com/api/docs/models/gpt-6.2-sol) per million tokens are $2 input, $0.10 cached input and $10 output including reasoning. Use reported input, cached and output token counts. Reconcile any separately billed cache writes or other adjustments with the dashboard.

The initial plan specified 100 sessions of 100 completed hands, 200 BB per deal and full visible history. GPT-6.2 Sol used medium reasoning and poker_decision_v1. The plan included a one-session pilot, checks of both seats, visibility, wagers, server totals and settlements, and stops for unresolved submissions, invalid decisions, context overflow, budget exhaustion or protocol drift.

At 49.5 earlier hands on average, assume roughly 200 tokens per prior hand plus 1,100 current input tokens, two decisions per hand and 100 output tokens per decision. With no cache hits, that costs $4.60 per session or $460 for all 100 sessions. A 5% retry allowance raises the forecast to **$483**, a **$268 shortfall** against the limit. Measure cost and runtime before checking win rates. The 21 offline client, recovery and scoring tests passed, including a simulated cutoff before submission.
