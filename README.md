# Eval & Cost-Routing Engine

**Live Demo → [eval-cost-router.vercel.app](https://eval-cost-router.vercel.app)**  
**Deploy → [eval-cost-router-fi4yeam2j-rcortez056-8754.vercel.app](https://eval-cost-router-fi4yeam2j-rcortez056-8754.vercel.app)**

A production-ready LLM routing system that dynamically selects the optimal model for each query based on complexity scoring — cutting inference costs by 60–80% while maintaining quality thresholds.

---

## What It Does

Most teams default to GPT-4o for every query. That's expensive. This engine analyzes each query's complexity score (0–10) and routes it to the cheapest model that can handle it at acceptable quality.

| Complexity | Model | Cost/1K tokens |
|---|---|---|
| 0–3 (Simple) | GPT-4o Mini | $0.00015 |
| 4–6 (Moderate) | Claude Haiku | $0.00025 |
| 7–10 (Complex) | GPT-4o Full | $0.005 |

---

## Features

- **Live routing feed** — real-time query routing decisions with model selection, token count, and cost per query
- **Eval scoring** — Faithfulness, Relevance, Coherence, Groundedness tracked across all routed queries
- **Cost savings tracker** — cumulative savings vs always using GPT-4o Full
- **Routing policy panel** — visual breakdown of complexity thresholds and model assignments
- **KPI dashboard** — total queries, total saved, avg quality score, routing distribution

---

## Architecture

```
Incoming Query
      │
      ▼
Complexity Scorer (0–10)
      │
      ├── Score 0–3 ──► GPT-4o Mini   (fast, cheap)
      ├── Score 4–6 ──► Claude Haiku  (balanced)
      └── Score 7–10 ──► GPT-4o Full  (deep reasoning)
                │
                ▼
         Eval Pipeline
    (Faithfulness · Relevance
     Coherence · Groundedness)
                │
                ▼
         Cost Ledger + Dashboard
```

---

## Built With

- Pure HTML/CSS/JavaScript — zero frameworks, zero backends
- Runs entirely in the browser
- Deterministic complexity scoring engine
- Live streaming simulation at 2.5–4.5s intervals

---

## Use Cases

- Enterprise AI cost governance
- Multi-tenant LLM platforms with per-query billing
- Agentic pipelines with mixed-complexity subtasks
- LLM eval infrastructure for quality assurance

---

## Author

**Ramon Cortez** · AI Systems Architect  
[LinkedIn](https://linkedin.com/in/ramon-cortez-a227a2112)
