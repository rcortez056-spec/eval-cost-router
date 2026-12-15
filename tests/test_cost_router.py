import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import cost_router as cr

HERE = os.path.dirname(__file__)


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


class ScoreTests(unittest.TestCase):
    def test_simple_lookup_scores_low(self):
        self.assertLessEqual(cr.score_complexity("What is the capital of France?").value, 3)

    def test_reasoning_request_scores_high(self):
        text = ("Compare event sourcing and CRUD, explain the trade-offs, "
                "and recommend one for a small team.")
        self.assertGreaterEqual(cr.score_complexity(text).value, 7)

    def test_score_is_clamped_0_to_10(self):
        low = cr.score_complexity("Who?").value
        high = cr.score_complexity(("analyze compare design prove derive debug " * 60)).value
        self.assertEqual(low, 0)
        self.assertEqual(high, 10)

    def test_reasons_explain_the_score(self):
        s = cr.score_complexity("Write a Python function that sorts a list.")
        self.assertTrue(any("generation" in r for r in s.reasons))

    def test_plural_reasoning_terms_match(self):
        s = cr.score_complexity("trade-offs")
        self.assertTrue(any("trade-off" in r for r in s.reasons))

    def test_estimate_tokens(self):
        self.assertEqual(cr.estimate_tokens("abcd"), 1)
        self.assertEqual(cr.estimate_tokens("abcde"), 2)
        self.assertEqual(cr.estimate_tokens(""), 1)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.r = cr.Router()

    def test_tier_boundaries(self):
        self.assertEqual(self.r._tier_for(0)["name"], "mini")
        self.assertEqual(self.r._tier_for(3)["name"], "mini")
        self.assertEqual(self.r._tier_for(4)["name"], "haiku")
        self.assertEqual(self.r._tier_for(6)["name"], "haiku")
        self.assertEqual(self.r._tier_for(7)["name"], "full")
        self.assertEqual(self.r._tier_for(10)["name"], "full")

    def test_cost_uses_provided_tokens(self):
        d = self.r.route("What is 2+2?", tokens=2000)
        self.assertEqual(d.token_source, "provided")
        self.assertAlmostEqual(d.cost, 2 * 0.00015)
        self.assertAlmostEqual(d.baseline_cost, 2 * 0.005)
        self.assertGreater(d.saved, 0)

    def test_estimated_tokens_are_labelled(self):
        self.assertEqual(self.r.route("What is 2+2?").token_source, "estimated")

    def test_baseline_is_most_expensive_tier(self):
        self.assertEqual(self.r.baseline["name"], "full")

    def test_full_tier_saves_nothing(self):
        d = self.r.route("Design a system and explain the trade-offs, then recommend one.",
                         tokens=1000)
        self.assertEqual(d.tier, "full")
        self.assertAlmostEqual(d.saved, 0.0)

    def test_min_tier_raises_but_never_lowers(self):
        d = self.r.route("Who wrote Hamlet?", min_tier="haiku")
        self.assertEqual(d.tier, "haiku")
        self.assertTrue(any("minimum tier" in x for x in d.reasons))
        hard = "Design a system, compare options, explain the trade-offs and recommend one."
        self.assertEqual(self.r.route(hard, min_tier="mini").tier, "full")

    def test_bad_input_is_rejected(self):
        with self.assertRaises(ValueError):
            self.r.route("   ")
        with self.assertRaises(ValueError):
            self.r.route("hi", tokens=0)
        with self.assertRaises(ValueError):
            self.r.route("hi", min_tier="nope")

    def test_escalate_moves_up_one_tier_and_keeps_tokens(self):
        d = self.r.route("Who wrote Hamlet?", tokens=1000)
        up = self.r.escalate(d)
        self.assertEqual(up.tier, "haiku")
        self.assertEqual(up.tokens, 1000)
        self.assertAlmostEqual(up.cost, 0.00025)
        self.assertEqual(self.r.escalate(self.r.escalate(up)).tier, "full")

    def test_escalate_at_top_is_a_no_op(self):
        d = self.r.route("Design a system, compare options and explain the trade-offs.")
        self.assertIs(self.r.escalate(d), d)

    def test_custom_tiers(self):
        tiers = [{"name": "a", "label": "A", "max_complexity": 5, "price_per_1k": 0.1},
                 {"name": "b", "label": "B", "max_complexity": 10, "price_per_1k": 1.0}]
        r = cr.Router(tiers)
        self.assertEqual(r.route("Who wrote Hamlet?").tier, "a")

    def test_top_tier_must_cover_10(self):
        with self.assertRaises(ValueError):
            cr.Router([{"name": "a", "label": "A", "max_complexity": 5, "price_per_1k": 1}])
        with self.assertRaises(ValueError):
            cr.Router([])


class LedgerTests(unittest.TestCase):
    def test_summary_math(self):
        r = cr.Router()
        led = cr.Ledger()
        led.record(r.route("Who wrote Hamlet?", tokens=1000))
        led.record(r.route("Design a system, compare options and explain the trade-offs.",
                           tokens=1000))
        s = led.summary()
        self.assertEqual(s["queries"], 2)
        self.assertAlmostEqual(s["cost"], 0.00015 + 0.005)
        self.assertAlmostEqual(s["baseline_cost"], 0.01)
        self.assertAlmostEqual(s["saved"], 0.01 - 0.00515)
        self.assertEqual(s["by_tier"], {"mini": 1, "full": 1})
        self.assertEqual(s["estimated_token_share"], 0.0)

    def test_empty_summary(self):
        s = cr.Ledger().summary()
        self.assertEqual(s["queries"], 0)
        self.assertEqual(s["saved_pct"], 0.0)

    def test_jsonl_round_trip(self):
        r = cr.Router()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ledger.jsonl")
            led = cr.Ledger(path)
            led.record(r.route("Who wrote Hamlet?"))
            led.record(r.route("Define latency"))
            back = cr.Ledger.load(path)
            self.assertEqual(back.summary(), led.summary())
            self.assertEqual(len(back.entries), 2)


class EvaluationTests(unittest.TestCase):
    """Accuracy floors guard against regressions. They are not a quality claim."""

    def test_tuning_set(self):
        res = cr.evaluate(cr.Router(), load("labelled_tuning.json"))
        self.assertGreaterEqual(res["accuracy"], 0.95)

    def test_held_out_set(self):
        res = cr.evaluate(cr.Router(), load("labelled_held_out.json"))
        self.assertGreaterEqual(res["accuracy"], 0.90)

    def test_every_label_is_a_known_tier(self):
        names = {t["name"] for t in cr.DEFAULT_TIERS}
        for f in ("labelled_tuning.json", "labelled_held_out.json"):
            for item in load(f):
                self.assertIn(item["tier"], names)


class CliTests(unittest.TestCase):
    def test_cli_routes_a_file_and_prints_summary(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q.txt")
            with open(q, "w", encoding="utf-8") as f:
                f.write("Who wrote Hamlet?\n\nDefine latency\n")
            out = io.StringIO()
            with redirect_stdout(out):
                code = cr.main([q])
            self.assertEqual(code, 0)
            self.assertIn("2 queries", out.getvalue())

    def test_cli_eval(self):
        out = io.StringIO()
        with redirect_stdout(out):
            cr.main(["--eval", os.path.join(HERE, "labelled_tuning.json")])
        self.assertIn("correct", out.getvalue())


if __name__ == "__main__":
    unittest.main()
