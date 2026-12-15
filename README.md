# Eval & Cost-Routing Engine

![tests](https://github.com/rcortez056-spec/eval-cost-router/actions/workflows/tests.yml/badge.svg)

A small Python module that scores how complex a query is, picks a model tier for it, and keeps a ledger of what that cost compared with always using the largest model. It also includes a browser simulation of the same idea.

**Simulation page:** [eval-cost-router.vercel.app](https://eval-cost-router.vercel.app) (scripted sample queries and random quality numbers; it does not run the Python code)

## What is real code
`cost_router.py` is one file of Python standard library, with no dependencies.

- **Complexity scorer.** `score_complexity(text)` returns a 0 to 10 score and the reasons for it. It uses fixed text rules: length, reasoning words (compare, trade-off, debug, prove), generation words (write a, summarize, extract), code and math patterns, extra questions, and a deduction for short lookup questions.
- **Router.** `Router.route(text)` maps the score to a tier and prices it. You can pass the real token count from an API response, or it estimates about 4 characters per token and labels the result as estimated. `min_tier` sets a floor and `escalate()` moves a decision up one tier.
- **Ledger.** `Ledger` records each decision, saves them as JSON lines, and totals cost against the always-largest baseline.
- **CLI.** `python cost_router.py queries.txt` routes one query per line and prints a summary. `python cost_router.py --eval tests/labelled_held_out.json` scores the router against hand labels.

```
$ python cost_router.py tests/sample_queries.txt
mini  score=0  tokens~8    $0.00000  What is the capital of France?
haiku score=4  tokens~18   $0.00000  Write a polite email asking a client to reschedule Thursday'
full  score=7  tokens~22   $0.00011  Compare Kafka and RabbitMQ, explain the trade-offs, and reco
...
6 queries  cost $0.00023  always-full $0.00048  saved 53%
```

| Complexity | Tier | Example price per 1K tokens |
|---|---|---|
| 0-3 | mini (GPT-4o Mini) | $0.00015 |
| 4-6 | haiku (Claude Haiku) | $0.00025 |
| 7-10 | full (GPT-4o Full) | $0.005 |

Tiers and prices are plain data: pass your own list to `Router(tiers)`.

## Tests
```
python -m unittest discover -s tests -t .
```
25 tests cover scoring, tier boundaries, cost math, the minimum-tier floor, escalation, bad input, the ledger summary and file round trip, and the CLI. CI runs them on Python 3.9 to 3.13.

## How accurate is the scorer
I wrote 48 queries by hand and labelled the tier each one should use: 24 in a tuning set and 24 in a held-out set. I adjusted the rules using the tuning set only, then ran the held-out set once.

| Set | Correct |
|---|---|
| Tuning (rules were adjusted on these) | 24 of 24 |
| Held-out (run once, not tuned on) | 23 of 24 |

The one held-out miss: "Outline a five-slide presentation about onboarding new clients" was sent to mini and should have gone to haiku. I left it as is rather than tune on the held-out set.

These numbers show the rules agree with my own labels on a small set. They are not a measure of answer quality, and 24 queries is too few to say how it behaves on real traffic.

## Honest limits
- **No model is called.** Nothing is sent to any API. Costs are computed from token counts you pass in or an estimate.
- **The labels are one person's judgment.** A different reviewer could label some of the 48 queries differently.
- **The scorer is keyword and length rules.** It can be fooled: a short question that needs deep reasoning scores low, and a long easy one scores high. It does not understand meaning.
- **Token counts are estimated** unless you pass real ones. The estimate (characters divided by 4) can be off by a wide margin, especially for code and non-English text.
- **One blended price per 1K tokens.** Real providers price input and output tokens separately.
- **Prices are example figures** and may not match any provider's current price list.
- **No quality check.** `escalate()` exists, but nothing in this repo decides when to call it. There are no eval scores from a judge model or reference answers.
- **The savings figure depends on the query mix.** The 53% above is for six sample queries. The 38% on the simulation page is for its own 18 sample queries with preset scores.
- **The simulation page is separate.** Its quality and latency numbers are random values, and its complexity scores are preset, not computed by this module.

## Planned (not built)
- A judge-model or reference-answer check that decides when to escalate.
- Separate input and output token prices.
- Reading real token counts from provider API responses automatically.

## Author
Ramon Cortez, AI Systems Architect. [LinkedIn](https://linkedin.com/in/ramon-cortez-a227a2112)
