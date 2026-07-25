"""Tests for the production-gap upgrades: tracing, cost/fan-out discipline,
grader calibration, and the HITL checkpoint. Each traces to a research finding."""
import unittest

from src.budget import advise_fanout, CostMeter
from src.evals import calibrate
from src.graph import adversarial_verify, hitl_checkpoint
from src.harness import BudgetExhausted, Harness, default_tools
from src.trace import NullTracer, Tracer


class TestFanoutDecision(unittest.TestCase):
    def test_single_when_not_parallel(self):
        # code-like work: slices depend on each other -> single agent wins
        a = advise_fanout(n_slices=5, parallelizable=False, exceeds_one_context=True, high_value=True)
        self.assertEqual(a.mode, "single")

    def test_single_when_cheap_and_fits(self):
        a = advise_fanout(n_slices=3, parallelizable=True, exceeds_one_context=False, high_value=False)
        self.assertEqual(a.mode, "single")   # 3-10x tokens not justified

    def test_fanout_when_parallel_and_overflowing(self):
        a = advise_fanout(n_slices=3, parallelizable=True, exceeds_one_context=True, high_value=False)
        self.assertEqual(a.mode, "fanout")


class TestCostFailClosed(unittest.TestCase):
    def test_cost_ceiling_fails_closed(self):
        h = Harness(tools=default_tools(), cost=CostMeter(byte_budget=1))
        h.cost.charge(1000)                  # blow the ceiling
        with self.assertRaises(BudgetExhausted):
            h.spawn(lambda ctx, t, task, mat: 1, "t", "material")


class TestTrace(unittest.TestCase):
    def test_tracer_records_and_counts(self):
        t = Tracer()
        t.emit("spawn", "x"); t.emit("verify", "y", accepted=True)
        self.assertEqual(t.counts(), {"spawn": 1, "verify": 1})
        self.assertIn("accepted", t.to_jsonl())

    def test_null_tracer_is_silent(self):
        t = NullTracer()
        t.emit("spawn", "x")
        self.assertEqual(t.events, [])


class TestCalibration(unittest.TestCase):
    def test_detects_brittle_false_negative(self):
        # grader that rejects zero-sum sheets; human accepts a legit zero sheet
        grader = lambda s: "keep" in s
        cal = calibrate(grader, [("keep", True), ("drop-but-valid", True), ("junk", False)])
        self.assertLess(cal.agreement, 1.0)
        self.assertIn("drop-but-valid", cal.false_negatives)
        self.assertFalse(cal.trustworthy())


class TestHITL(unittest.TestCase):
    def test_default_auto_approves(self):
        h = Harness(tools=default_tools())
        self.assertTrue(hitl_checkpoint(h, {"x": 1}, approve=None))

    def test_human_can_block(self):
        h = Harness(tools=default_tools())
        self.assertFalse(hitl_checkpoint(h, {"x": 1}, approve=lambda a: False))


if __name__ == "__main__":
    unittest.main()
