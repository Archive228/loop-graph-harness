"""The whole pipeline, wired bottom-up: LOOP inside GRAPH inside HARNESS.

Run it:  ./run.sh      (no API key, no network)

What you see:
  - a FAN-OUT DECISION: the harness checks whether a graph is even justified before
    reaching for sub-agents (multi-agent costs 3-10x tokens - not a default);
  - three loop-workers, each summing one sheet in its own clean context;
  - the sheet containing "0s" fails attempt 1 and the loop fixes it (real jagged bug);
  - a TRACE of every attempt, spawn, verify, and checkpoint;
  - an adversarial checker + a human-in-the-loop checkpoint before anything ships;
  - a GRADER CALIBRATION run - the verifier audited against human labels;
  - the proxy COST report and the parent context staying tiny.
"""
from __future__ import annotations

from .budget import advise_fanout
from .evals import calibrate
from .graph import adversarial_verify, fan_out, GraphResult, hitl_checkpoint
from .harness import Harness, default_tools
from .trace import Tracer
from .workers import _parse_v2, sum_sheet_worker

# Three "sheets" of durations. Sheet B contains "0s" — the input that breaks attempt 1.
SHEETS = {
    "sheet-A: builds": "1h52m\n30m\n2h\n45m",
    "sheet-B: tests":  "15m\n0s\n1h05m\n30s",     # <-- the jagged edge lives here
    "sheet-C: deploys": "3h\n20m\n10m",
}


def run() -> GraphResult:
    tracer = Tracer()
    harness = Harness(tools=default_tools(), spawn_budget=16, tracer=tracer)

    # LAYER 2 DECISION — should we even fan out? (research: graph is a costed choice)
    advice = advise_fanout(
        n_slices=len(SHEETS), parallelizable=True,
        exceeds_one_context=True, high_value=False,
    )
    print(f"FAN-OUT DECISION: {advice.mode.upper()} - {advice.reason}\n")

    # LAYER 2 — GRAPH: fan out one loop-worker per sheet (78:52, 79:12).
    items = [(f"sum sheet: {name}", body) for name, body in SHEETS.items()]
    parts = fan_out(harness, sum_sheet_worker, items)

    # merge (plain code — no agent needed to add three numbers).
    total = sum(p["total"] for p in parts if p["ok"])
    merged = {"grand_total_seconds": total, "sheets": len(parts)}

    # LAYER 2 — adversarial verify in a fresh context (67:25, 69:04).
    def rules(artifact: dict) -> list[str]:
        bad = []
        if artifact["grand_total_seconds"] <= 0:
            bad.append("non-positive grand total")
        if artifact["sheets"] != len(SHEETS):
            bad.append("sheet count mismatch")
        return bad

    verified = adversarial_verify(harness, merged, rules)
    # human-in-the-loop checkpoint before we "ship" (auto-approves offline).
    approved = hitl_checkpoint(harness, merged, approve=None)

    # ---- report -------------------------------------------------------------
    print("LOOP results (one worker per sheet):")
    for p in parts:
        tag = "PASS" if p["ok"] else "FAIL"
        note = "  <- attempt 1 failed on '0s', loop retried" if p["attempts"] > 1 else ""
        print(f"  {tag}  {p['sheet']:20} total={p['total']}s  attempts={p['attempts']}{note}")

    print("\nHARNESS event log (parent context grows by RESULTS, not by sheets):")
    for e in harness.events:
        print("  " + e)

    print(f"\nGRAPH merge: {merged}")
    print(f"ADVERSARIAL verify (fresh context): {'ACCEPTED' if verified else 'REJECTED'}")
    print(f"HITL checkpoint: {'APPROVED' if approved else 'BLOCKED'} (auto - plug a human in prod)")

    # ---- grader calibration (audit the verifier against human labels) --------
    # A rule that accepts a sheet only if it parses AND totals > 0.
    def sheet_grader(sheet: str) -> bool:
        try:
            return sum(_parse_v2(ln) for ln in sheet.splitlines()) > 0
        except Exception:  # noqa: BLE001
            return False
    labelled = [
        ("1h\n30m", True),      # valid, human says OK
        ("0s\n0m", True),       # a real zero-duration sheet a human would ACCEPT...
        ("garbage", False),     # nonsense, human says bad
    ]
    cal = calibrate(sheet_grader, labelled)
    print(f"\nGRADER CALIBRATION: {cal.agreement:.0%} agreement with human labels"
          f" | trustworthy={cal.trustworthy()}")
    if cal.false_negatives:
        print(f"  brittle on (rejected valid work): {cal.false_negatives}"
              f"  <- this is the false-negative risk of rule-first grading")

    print(f"\nTRACE ({sum(1 for _ in tracer.events)} events): {tracer.counts()}")
    print(harness.cost.report())
    print("parent (main-agent) context size:", harness.parent.size, "bytes",
          "- it never held a full sheet.")

    return GraphResult(merged=merged, parts=parts, verified=verified and approved)


if __name__ == "__main__":
    result = run()
    raise SystemExit(0 if result.verified else 1)
