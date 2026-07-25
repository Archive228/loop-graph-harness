"""The actual work a loop-worker does, kept deliberately small and HONEST.

The task: read a "sheet" of duration strings ("1h52m", "30m", "45s", ...) and total it
in seconds. Attempt 1 uses a parser with a genuinely common bug — it reads only the FIRST
unit of each entry (`re.search` instead of `re.findall`), so it is exactly right on
single-unit entries ("30m", "2h") and silently wrong on multi-unit ones ("1h52m" -> 3600
instead of 6720). It does not raise; it returns a plausible wrong number. The verifier —
a golden total written BEFORE any parser exists — catches the mismatch, and the loop
retries with the correct parser.

    Karpathy 10:35 — models are "jagged": they peak on the obvious inputs and are
    "rougher on the edges" one input over. A silently-wrong multi-unit sum is that edge:
    it looks right, it isn't, and only a value check written up front catches it.

Nothing is faked to pass. The failure is real and returns a wrong value (not an
exception), which is the harder, more honest case: review would miss it.
"""
from __future__ import annotations

import re

from .harness import Context
from .loop import Report, run_loop

_SCALE = {"h": 3600, "m": 60, "s": 1}
_UNIT = re.compile(r"(\d+)\s*([hms])")


def _parse_v1(text: str) -> int:
    """Attempt 1. BUG: reads only the first unit of each entry.

    Correct on single-unit entries ("30m" -> 1800, "2h" -> 7200); silently wrong on
    multi-unit entries ("1h52m" -> 3600, not 6720). No exception — a plausible wrong sum.
    """
    m = _UNIT.search(text.strip().lower())
    if not m:
        raise ValueError(f"not a duration: {text!r}")
    return int(m.group(1)) * _SCALE[m.group(2)]


def _parse_v2(text: str) -> int:
    """Attempt 2. Correct: sum every unit in the entry."""
    parts = _UNIT.findall(text.strip().lower())
    if not parts:
        raise ValueError(f"not a duration: {text!r}")
    return sum(int(amount) * _SCALE[unit] for amount, unit in parts)


def sum_sheet_worker(ctx: Context, tools, task: str, material: str, expected: int) -> dict:
    """A loop-worker. Runs entirely inside its own `ctx` (the harness gave it a clean one).

    `material` is the sheet — potentially thousands of lines. The worker reads all of it
    here, in its own window, and returns a tiny dict. That is how it protects the main
    agent's context. `expected` is the golden total: the spec, known before generation.
    """
    # gather: pull just the duration lines using the harness's grep tool (16:38).
    lines = tools["grep"](r"\d+\s*[hms]", material)
    ctx.add(f"gathered {len(lines)} lines")

    # the verifier is written BEFORE we choose a parser (68:01). It IS the spec: the sum
    # must equal the golden `expected`. A wrong-but-plausible parse fails this — that is
    # the live, load-bearing check, not a try/except.
    def verify(candidate: dict) -> Report:
        fails = []
        if candidate.get("error"):
            fails.append(candidate["error"])
        elif candidate["total"] != expected:
            fails.append(f"total {candidate['total']} != expected {expected}")
        return Report(not fails, fails)

    # action: attempt 1 uses the buggy v1, any later attempt uses v2 (loop feeds failures back).
    def act(sheet: str, prior_failures: list[str]) -> dict:
        parse = _parse_v1 if not prior_failures else _parse_v2
        try:
            total = sum(parse(ln.strip()) for ln in lines)
            return {"total": total, "count": len(lines)}
        except Exception as exc:                    # noqa: BLE001
            return {"total": 0, "count": 0, "error": f"{type(exc).__name__}: {exc}"}

    name = task.split(":", 1)[-1].strip() or "sheet"
    result = run_loop(material, act, verify, max_attempts=3,
                      tracer=tools.get("_tracer"), label=name)
    if not result.accepted:
        return {"sheet": name, "total": None, "attempts": result.attempts, "ok": False}
    return {
        "sheet": name,
        "total": result.value["total"],
        "attempts": result.attempts,
        "ok": True,
    }
