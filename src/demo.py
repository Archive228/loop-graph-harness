"""The whole pipeline, wired bottom-up: LOOP inside GRAPH inside HARNESS.

Run it:  ./run.sh      (no API key, no network)

What you see:
  - three loop-workers, each summing one sheet in its own clean context;
  - the sheet containing "0s" fails attempt 1 and the loop fixes it (real jagged bug);
  - the harness event log showing the parent context grows by RESULTS, not by sheets;
  - an adversarial checker verifying the merge in a fresh window before anything ships.
"""
from __future__ import annotations

from .graph import adversarial_verify, fan_out, GraphResult
from .harness import Harness, default_tools
from .workers import sum_sheet_worker

# Three "sheets" of durations. Sheet B contains "0s" — the input that breaks attempt 1.
SHEETS = {
    "sheet-A: builds": "1h52m\n30m\n2h\n45m",
    "sheet-B: tests":  "15m\n0s\n1h05m\n30s",     # <-- the jagged edge lives here
    "sheet-C: deploys": "3h\n20m\n10m",
}


def run() -> GraphResult:
    harness = Harness(tools=default_tools(), spawn_budget=16)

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

    # ---- report -------------------------------------------------------------
    print("LOOP results (one worker per sheet):")
    for p in parts:
        tag = "PASS" if p["ok"] else "FAIL"
        note = "  <- attempt 1 failed on '0s', loop retried" if p["attempts"] > 1 else ""
        print(f"  {tag}  {p['sheet']:20} total={p['total']}s  attempts={p['attempts']}{note}")

    print("\nHARNESS event log (note: parent context grows by RESULTS, not by sheets):")
    for e in harness.events:
        print("  " + e)

    print(f"\nGRAPH merge: {merged}")
    print(f"ADVERSARIAL verify (fresh context): {'ACCEPTED' if verified else 'REJECTED'}")
    print("\nparent (main-agent) context size:", harness.parent.size, "bytes",
          "— it never held a full sheet.")

    return GraphResult(merged=merged, parts=parts, verified=verified)


if __name__ == "__main__":
    result = run()
    raise SystemExit(0 if result.verified else 1)
