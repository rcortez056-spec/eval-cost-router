# Eval & Cost-Routing Engine (Simulation)

**Demo:** [eval-cost-router.vercel.app](https://eval-cost-router.vercel.app)

A browser simulation of routing LLM queries to different model tiers by complexity, with a running comparison against always using the largest model. It is one static HTML page.

## What the demo does
Every few seconds it picks one of 18 sample queries. Each query has a preset complexity score (0 to 10) and a token count. The routing rule sends it to a tier, and the page adds up the cost and compares it with sending everything to the largest model.

| Complexity | Tier | Example price per 1K tokens |
|---|---|---|
| 0-3 | GPT-4o Mini | $0.00015 |
| 4-6 | Claude Haiku | $0.00025 |
| 7-10 | GPT-4o Full | $0.005 |

On those 18 sample queries, routing this way costs about 38% less than sending every query to the largest tier. That figure comes from the sample list and the example prices above, not from real traffic.

## Honest limits
- **No model is called.** Nothing is routed to a real API.
- **There is no complexity scorer.** Each sample query's score is written into the list. Only the routing rule (the table above) is real logic.
- **Quality and latency numbers are random.** The faithfulness, relevance, coherence, groundedness and latency figures are generated as random values around a fixed base per tier. They do not measure any model.
- **Prices are example figures** and may not match any provider's current price list.
- **The savings figure depends entirely on the sample mix.** A different mix of queries gives a different number.
- **No tests or CI**, because the only logic is a three-way threshold in one HTML page.

## Planned (not built)
- A real complexity scorer, tested against labelled queries.
- Real eval scores from a judge model or reference answers.
- A cost ledger fed by actual token counts from API responses.

## Author
Ramon Cortez, AI Systems Architect. [LinkedIn](https://linkedin.com/in/ramon-cortez-a227a2112)
