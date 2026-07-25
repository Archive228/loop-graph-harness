"""The whole pipeline, wired bottom-up: LOOP inside GRAPH inside HARNESS.

Run it:  ./run.sh      (no API key, no network)

What you see, and why each part is an HONEST proof (not a staged number):
  - a FAN-OUT DECISION driven by the REAL material size (tens of KB here) — so the graph
    is earned by measured data, not justified by a flag we flipped;
  - three loop-workers, each summing one big sheet in its own clean context;
  - a real jagged bug: attempt 1's parser reads only the first unit of each entry, so it
    is silently wrong on multi-unit sheets (A, B) and right on the single-unit sheet (C).
    The golden-total verifier catches the wrong VALUE and the loop retries;
  - the isolation proof: total material fanned through the workers is tens of KB, but the
    main agent's context stays ~200 bytes — because only small results come back;
  - a grader calibration that AGREES with human labels (the audit passing, not failing);
  - a trace and a proxy cost report.
"""
from __future__ import annotations

from .budget import advise_fanout
from .evals import calibrate
from .graph import adversarial_verify, fan_out, GraphResult, hitl_checkpoint
from .harness import Harness, default_tools
from .trace import Tracer
from .workers import _parse_v2, sum_sheet_worker

# Each sheet is a spec of (duration string, its correct seconds) — the golden values,
# written before any parser exists. Sheets A and B contain multi-unit entries (which the
# buggy attempt-1 parser gets wrong); sheet C is single-unit only (attempt-1 gets it right).
SHEET_SPEC = {
    "sheet-A: builds":  [("1h52m", 6720), ("30m", 1800), ("2h", 7200), ("45m", 2700)],
    "sheet-B: tests":   [("15m", 900), ("1h05m", 3900), ("30s", 30), ("2h10m", 7800)],
    "sheet-C: deploys": [("3h", 10800), ("20m", 1200), ("10m", 600), ("40m", 2400)],
}
REPEAT = 500   # pad each sheet to ~2,000 lines so its bytes are a realistic, measurable load


def _material(spec: list) -> str:
    block = "\n".join(s for s, _ in spec)
    return "\n".join([block] * REPEAT)


def _expected(spec: list) -> int:
    return sum(sec for _, sec in spec) * REPEAT


def run() -> GraphResult:
    tracer = Tracer()
    harness = Harness(tools=default_tools(), spawn_budget=16, tracer=tracer)

    materials = {name: _material(spec) for name, spec in SHEET_SPEC.items()}
    expected = {f"sum sheet: {name}": _expected(spec) for name, spec in SHEET_SPEC.items()}
    total_material_bytes = sum(len(m) for m in materials.values())

    # LAYER 2 DECISION — is a graph even justified? Decided from the MEASURED material size,
    # so the honest inputs return FANOUT (not a flag we flipped). Tune the threshold to your
    # real context budget; the point is that fan-out is a measured choice, not a reflex.
    advice = advise_fanout(
        n_slices=len(SHEET_SPEC), parallelizable=True,
        exceeds_one_context=(total_material_bytes > 20_000), high_value=False,
    )
    print(f"FAN-OUT DECISION: {advice.mode.upper()} - {advice.reason}")
    print(f"  (total material to process: {total_material_bytes:,} bytes across "
          f"{len(SHEET_SPEC)} sheets)\n")

    # LAYER 2 — GRAPH: fan out one loop-worker per sheet (78:52, 79:12).
    def worker(ctx, tools, task, material):
        return sum_sheet_worker(ctx, tools, task, material, expected[task])

    items = [(f"sum sheet: {name}", materials[name]) for name in SHEET_SPEC]
    parts = fan_out(harness, worker, items)

    # merge (plain code — no agent needed to add three numbers).
    grand = sum(p["total"] for p in parts if p["ok"])
    merged = {"grand_total_seconds": grand, "sheets": len(parts),
              "expected_sheets": len(SHEET_SPEC)}

    # LAYER 2 — independent verify in a fresh context (67:25, 69:04). `rules` is a pure
    # function of the artifact — the checker never sees the producer's data or reasoning.
    def rules(artifact: dict) -> list[str]:
        bad = []
        if artifact["grand_total_seconds"] <= 0:
            bad.append("non-positive grand total")
        if artifact["sheets"] != artifact["expected_sheets"]:
            bad.append("sheet count mismatch")
        return bad

    verified = adversarial_verify(harness, merged, rules)
    approved = hitl_checkpoint(harness, merged, approve=None)

    # ---- report -------------------------------------------------------------
    print("LOOP results (one worker per sheet):")
    for p in parts:
        tag = "PASS" if p["ok"] else "FAIL"
        note = "  <- attempt 1 undercounted a multi-unit entry, loop retried" if p["attempts"] > 1 else ""
        print(f"  {tag}  {p['sheet']:20} total={p['total']}s  attempts={p['attempts']}{note}")

    print("\nHARNESS event log (each child holds KILObytes; the parent grows by BYTES):")
    for e in harness.events:
        print("  " + e)

    print(f"\nGRAPH merge: {merged}")
    print(f"INDEPENDENT verify (fresh context): {'ACCEPTED' if verified else 'REJECTED'}")
    print(f"HITL checkpoint: {'APPROVED' if approved else 'BLOCKED'} (auto - plug a human in prod)")

    # grader calibration: audit a REAL acceptance rule against human labels. It should
    # AGREE — that is the audit passing. (evals.py shows how it catches a brittle grader.)
    def parses_fully(sheet: str) -> bool:
        try:
            return sum(_parse_v2(ln) for ln in sheet.splitlines() if ln.strip()) > 0
        except Exception:  # noqa: BLE001
            return False
    labelled = [("1h\n30m", True), ("3h\n20m\n10m", True), ("garbage\nxyz", False)]
    cal = calibrate(parses_fully, labelled)
    print(f"\nGRADER CALIBRATION: {cal.agreement:.0%} agreement with human labels"
          f" | trustworthy={cal.trustworthy()}")

    print(f"\nTRACE ({len(tracer.events)} events): {tracer.counts()}")
    print(harness.cost.report())

    # THE ISOLATION PROOF: material fanned through workers vs. what the parent actually held.
    print(f"\nISOLATION: {total_material_bytes:,} bytes of sheets processed, but the main "
          f"agent's context is {harness.parent.size} bytes")
    print(f"  -> {total_material_bytes // max(harness.parent.size,1)}x smaller than the raw "
          f"material. Only distilled results crossed the boundary.")

    return GraphResult(merged=merged, parts=parts, verified=verified and approved)


if __name__ == "__main__":
    result = run()
    raise SystemExit(0 if result.verified else 1)
