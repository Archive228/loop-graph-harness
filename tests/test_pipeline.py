"""Tests cover the PIPELINE, not the numbers a worker happened to produce.

Key things pinned:
  - the loop genuinely fails attempt 1 on multi-unit entries and recovers (not faked);
  - the harness never leaks a full sheet into the parent context (isolation holds);
  - the independent verifier can actually reject a bad merge (the gate has teeth).
"""
import unittest

from src.demo import run, SHEET_SPEC
from src.graph import adversarial_verify, fan_out
from src.harness import Harness, default_tools
from src.loop import Report, run_loop
from src.workers import _parse_v1, _parse_v2, sum_sheet_worker


class TestLoop(unittest.TestCase):
    def test_jagged_bug_is_real(self):
        # attempt-1 parser is exactly right on SINGLE-unit entries...
        self.assertEqual(_parse_v1("30m"), 1800)
        self.assertEqual(_parse_v1("2h"), 7200)
        # ...and silently WRONG on multi-unit ones (reads only the first unit).
        self.assertEqual(_parse_v1("1h52m"), 3600)   # bug: should be 6720
        # the fixed parser sums every unit.
        self.assertEqual(_parse_v2("1h52m"), 6720)

    def test_loop_recovers_from_failure(self):
        calls = {"n": 0}

        def act(material, prior_failures):
            calls["n"] += 1
            return "good" if prior_failures else "bad"

        def verify(c):
            return Report(c == "good", [] if c == "good" else ["not good"])

        r = run_loop("m", act, verify, max_attempts=3)
        self.assertTrue(r.accepted)
        self.assertEqual(r.attempts, 2)

    def test_loop_fails_closed(self):
        r = run_loop("m", lambda mat, f: "bad", lambda c: Report(False, ["nope"]), max_attempts=3)
        self.assertFalse(r.accepted)
        self.assertIsNone(r.value)


class TestHarness(unittest.TestCase):
    def test_child_context_is_not_forked_from_parent(self):
        h = Harness(tools=default_tools())
        h.parent.add("X" * 5000)                     # parent already big
        seen = {}

        def worker(ctx, tools, task, material):
            seen["child_has_parent_data"] = any("XXXX" in m for m in ctx.messages)
            return "tiny"

        h.spawn(worker, "t", "big material " * 100)
        self.assertFalse(seen["child_has_parent_data"])   # child never saw parent's window

    def test_parent_grows_by_result_not_material(self):
        h = Harness(tools=default_tools())
        before = h.parent.size
        big = "line\n" * 10000
        h.spawn(lambda ctx, t, task, mat: {"ok": 1}, "t", big)
        self.assertLess(h.parent.size - before, 100)      # grew by the dict repr, not 50KB

    def test_spawn_budget_enforced(self):
        from src.harness import BudgetExhausted
        h = Harness(tools=default_tools(), spawn_budget=2)
        w = lambda ctx, t, task, mat: 1
        h.spawn(w, "a", "m"); h.spawn(w, "b", "m")
        with self.assertRaises(BudgetExhausted):
            h.spawn(w, "c", "m")


class TestGraph(unittest.TestCase):
    def test_adversarial_verifier_rejects_bad_artifact(self):
        h = Harness(tools=default_tools())
        ok = adversarial_verify(h, {"grand_total_seconds": 10, "sheets": 3},
                                 lambda a: [] if a["grand_total_seconds"] > 0 else ["neg"])
        self.assertTrue(ok)
        bad = adversarial_verify(h, {"grand_total_seconds": -1, "sheets": 3},
                                 lambda a: [] if a["grand_total_seconds"] > 0 else ["neg"])
        self.assertFalse(bad)

    def test_fan_out_one_result_per_item(self):
        h = Harness(tools=default_tools())
        # a small sheet with a known golden total, using the real worker + spec check
        material = "\n".join(["1h52m", "30m"] * 3)     # (6720+1800)*3 = 25560
        def worker(ctx, tools, task, mat):
            return sum_sheet_worker(ctx, tools, task, mat, expected=25560)
        parts = fan_out(h, worker, [("sum sheet: x", material)])
        self.assertEqual(len(parts), 1)
        self.assertTrue(parts[0]["ok"])
        self.assertEqual(parts[0]["total"], 25560)
        self.assertGreater(parts[0]["attempts"], 1)   # v1 undercounted "1h52m", loop fixed it


class TestEndToEnd(unittest.TestCase):
    def test_pipeline_runs_and_verifies(self):
        r = run()
        self.assertTrue(r.verified)
        self.assertEqual(r.merged["sheets"], 3)
        # sheet-A has a multi-unit entry — attempt 1 undercounts it, so the loop retries.
        a = next(p for p in r.parts if "sheet-A" in p["sheet"])
        self.assertGreater(a["attempts"], 1)
        # sheet-C is single-unit only — attempt 1 is already correct.
        c = next(p for p in r.parts if "sheet-C" in p["sheet"])
        self.assertEqual(c["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
