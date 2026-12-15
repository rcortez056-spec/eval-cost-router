"""Cost router: score a query's complexity, pick a model tier, track the cost.

Pure Python standard library. No model is called. The complexity scorer is a
set of fixed text rules (see score_complexity), not a trained model.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

# Example prices per 1K tokens. Replace them with your provider's real prices.
DEFAULT_TIERS = [
    {"name": "mini", "label": "GPT-4o Mini", "max_complexity": 3, "price_per_1k": 0.00015},
    {"name": "haiku", "label": "Claude Haiku", "max_complexity": 6, "price_per_1k": 0.00025},
    {"name": "full", "label": "GPT-4o Full", "max_complexity": 10, "price_per_1k": 0.005},
]

REASONING_TERMS = [
    "explain why", "why", "compare", "contrast", "analyze", "analyse", "evaluate",
    "trade-off", "tradeoff", "design", "architect", "derive", "prove", "optimize",
    "strategy", "step by step", "critique", "implications", "root cause", "debug",
    "refactor", "justify", "recommend", "explain how", "failure mode",
]
GENERATION_TERMS = [
    "write a", "write an", "draft", "summarize", "summarise", "rewrite", "extract",
    "classify", "outline", "give me", "generate", "create a",
]
SIMPLE_STARTS = (
    "what is", "what's", "define", "who", "when", "where", "how many", "convert",
    "translate", "spell", "list", "is ", "are ", "does ", "do ", "what time",
)
CODE_PATTERNS = [
    r"```", r"\bdef \w+\(", r"\bclass \w+", r"\bfunction\b", r"\bselect\b.+\bfrom\b",
    r"\bimport \w+", r"\btraceback\b", r"=>", r"\bstack trace\b",
]
MATH_PATTERNS = [
    r"\d\s*[\+\-\*/\^=]\s*\d", r"\bintegral\b", r"\bderivative\b", r"\bprobability\b",
    r"\bequation\b", r"\bmatrix\b",
]


@dataclass
class Score:
    value: int
    reasons: List[str] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    """Rough estimate: about 4 characters per token for English text."""
    return max(1, math.ceil(len(text) / 4))


def score_complexity(text: str) -> Score:
    """Return a 0-10 complexity score from fixed text rules, with the reasons."""
    lowered = text.lower().strip()
    words = len(lowered.split())
    value = 0
    reasons: List[str] = []

    if words > 150:
        value += 4; reasons.append("very long (>150 words): +4")
    elif words > 60:
        value += 3; reasons.append("long (61-150 words): +3")
    elif words > 20:
        value += 2; reasons.append("medium length (21-60 words): +2")
    elif words > 8:
        value += 1; reasons.append("short-medium (9-20 words): +1")

    hits = [t for t in REASONING_TERMS
            if re.search(r"\b" + re.escape(t) + r"(s|es)?\b", lowered)]
    if hits:
        add = min(6, 3 * len(hits))
        value += add; reasons.append("reasoning terms %s: +%d" % (hits[:3], add))

    gen = [t for t in GENERATION_TERMS if re.search(r"\b" + re.escape(t) + r"\b", lowered)]
    if gen:
        value += 3; reasons.append("generation task %s: +3" % gen[:2])

    if any(re.search(p, lowered) for p in CODE_PATTERNS):
        value += 2; reasons.append("contains code: +2")

    if any(re.search(p, lowered) for p in MATH_PATTERNS):
        value += 1; reasons.append("math: +1")

    extra_q = max(0, lowered.count("?") - 1)
    if extra_q:
        add = min(2, extra_q)
        value += add; reasons.append("%d extra question(s): +%d" % (extra_q, add))

    if len(re.findall(r"(?m)^\s*\d+[.)]\s", text)) >= 2:
        value += 1; reasons.append("numbered list: +1")

    if words <= 12 and lowered.startswith(SIMPLE_STARTS) and not hits:
        value -= 2; reasons.append("short lookup-style question: -2")

    return Score(max(0, min(10, value)), reasons)


@dataclass
class Decision:
    text: str
    score: int
    tier: str
    label: str
    tokens: int
    token_source: str  # "estimated" or "provided"
    cost: float
    baseline_cost: float
    reasons: List[str] = field(default_factory=list)

    @property
    def saved(self) -> float:
        return self.baseline_cost - self.cost


class Router:
    def __init__(self, tiers: Optional[List[Dict]] = None):
        self.tiers = sorted(DEFAULT_TIERS if tiers is None else tiers,
                            key=lambda t: t["max_complexity"])
        if not self.tiers:
            raise ValueError("at least one tier is required")
        if self.tiers[-1]["max_complexity"] < 10:
            raise ValueError("the top tier must cover complexity 10")
        # Baseline = always use the most expensive tier.
        self.baseline = max(self.tiers, key=lambda t: t["price_per_1k"])

    def _cost(self, tier: Dict, tokens: int) -> float:
        return tokens / 1000.0 * tier["price_per_1k"]

    def _tier_for(self, score: int) -> Dict:
        for tier in self.tiers:
            if score <= tier["max_complexity"]:
                return tier
        return self.tiers[-1]

    def route(self, text: str, tokens: Optional[int] = None,
              min_tier: Optional[str] = None) -> Decision:
        """Pick a tier. Pass real `tokens` from an API response when you have them."""
        if not text or not text.strip():
            raise ValueError("query text is empty")
        if tokens is not None and tokens <= 0:
            raise ValueError("tokens must be positive")
        sc = score_complexity(text)
        tier = self._tier_for(sc.value)
        reasons = list(sc.reasons)
        if min_tier is not None:
            names = [t["name"] for t in self.tiers]
            if min_tier not in names:
                raise ValueError("unknown tier: %s" % min_tier)
            if names.index(min_tier) > names.index(tier["name"]):
                tier = self.tiers[names.index(min_tier)]
                reasons.append("raised to minimum tier %s" % min_tier)
        source = "provided" if tokens is not None else "estimated"
        n = tokens if tokens is not None else estimate_tokens(text)
        return Decision(text, sc.value, tier["name"], tier["label"], n, source,
                        self._cost(tier, n), self._cost(self.baseline, n), reasons)

    def escalate(self, decision: Decision) -> Decision:
        """Move a decision one tier up, for example after a failed quality check."""
        names = [t["name"] for t in self.tiers]
        i = names.index(decision.tier)
        if i == len(names) - 1:
            return decision
        tier = self.tiers[i + 1]
        return Decision(decision.text, decision.score, tier["name"], tier["label"],
                        decision.tokens, decision.token_source,
                        self._cost(tier, decision.tokens), decision.baseline_cost,
                        decision.reasons + ["escalated to %s" % tier["name"]])


class Ledger:
    """Append-only record of routing decisions, optionally saved as JSON lines."""

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self.entries: List[Dict] = []

    def record(self, decision: Decision) -> None:
        entry = asdict(decision)
        entry["saved"] = decision.saved
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")

    @classmethod
    def load(cls, path: str) -> "Ledger":
        led = cls()
        with open(path, encoding="utf-8") as f:
            led.entries = [json.loads(line) for line in f if line.strip()]
        return led

    def summary(self) -> Dict:
        cost = sum(e["cost"] for e in self.entries)
        base = sum(e["baseline_cost"] for e in self.entries)
        by_tier: Dict[str, int] = {}
        for e in self.entries:
            by_tier[e["tier"]] = by_tier.get(e["tier"], 0) + 1
        return {
            "queries": len(self.entries),
            "cost": cost,
            "baseline_cost": base,
            "saved": base - cost,
            "saved_pct": ((base - cost) / base * 100.0) if base else 0.0,
            "by_tier": by_tier,
            "estimated_token_share": (
                sum(1 for e in self.entries if e["token_source"] == "estimated")
                / len(self.entries) if self.entries else 0.0),
        }


def evaluate(router: Router, labelled: List[Dict]) -> Dict:
    """Compare the router's tier with a hand-labelled tier for each query."""
    right = 0
    misses = []
    for item in labelled:
        got = router.route(item["text"]).tier
        if got == item["tier"]:
            right += 1
        else:
            misses.append({"text": item["text"], "expected": item["tier"], "got": got})
    n = len(labelled)
    return {"n": n, "correct": right, "accuracy": right / n if n else 0.0, "misses": misses}


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Route queries to a model tier and total the cost.")
    p.add_argument("file", nargs="?", help="text file with one query per line (default: stdin)")
    p.add_argument("--ledger", help="append decisions to this JSONL file")
    p.add_argument("--eval", dest="eval_file", help="JSON file of {text, tier} labels; prints accuracy")
    args = p.parse_args(argv)
    router = Router()

    if args.eval_file:
        with open(args.eval_file, encoding="utf-8") as f:
            res = evaluate(router, json.load(f))
        print("%d/%d correct (%.0f%%)" % (res["correct"], res["n"], res["accuracy"] * 100))
        for m in res["misses"]:
            print("  expected %-5s got %-5s  %s" % (m["expected"], m["got"], m["text"][:70]))
        return 0

    src = open(args.file, encoding="utf-8") if args.file else sys.stdin
    ledger = Ledger(args.ledger)
    for line in src:
        line = line.strip()
        if not line:
            continue
        d = router.route(line)
        ledger.record(d)
        print("%-5s score=%-2d tokens~%-4d $%.5f  %s" % (d.tier, d.score, d.tokens, d.cost, line[:60]))
    if args.file:
        src.close()
    s = ledger.summary()
    if s["queries"]:
        print("\n%d queries  cost $%.5f  always-%s $%.5f  saved %.0f%%  tiers %s" % (
            s["queries"], s["cost"], router.baseline["name"], s["baseline_cost"],
            s["saved_pct"], s["by_tier"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
