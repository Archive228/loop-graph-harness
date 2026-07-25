"""The actual work a loop-worker does, kept deliberately small and HONEST.

The task: read a "sheet" of duration strings ("1h52m", "30m", "0s", ...) and total it
in seconds. Attempt 1 uses a parser that is correct on every input a person would think
to try — and genuinely wrong on "0s". The verifier (written first) catches it, and the
loop retries with the fixed parser.

    Karpathy 10:35 — models are "jagged": they peak on the obvious inputs and are
    "rougher on the edges" one input over. "0s" is that edge.

Nothing here is faked to pass. The failure is real; run it and watch attempt 1 raise.
"""
from __future__ import annotations

import re

from .harness import Context
from .loop import Report, run_loop

_SCALE = {"h": 3600, "m": 60, "s": 1}


def _parse_v1(text: str) -> int:
    """Attempt 1. Looks bulletproof. Correct on 1h52m, 30m, 2h, 45s. Dies on '0s'."""
    text = text.strip().lower()
    h = re.search(r"(\d+)h", text)
    m = re.search(r"(\d+)m", text)
    s = re.search(r"(\d+)s", text)
    hours = int(h.group(1)) if h else 0
    mins = int(m.group(1)) if m else 0
    secs = int(s.group(1)) if s else 0
    if hours or mins or secs:                       # <-- for "0s" this is 0 or 0 or 0 = False
        return hours * 3600 + mins * 60 + secs
    return int(text)                                # ...so int("0s") raises. Jagged.


def _parse_v2(text: str) -> int:
    """Attempt 2. Boring and total."""
    parts = re.findall(r"(\d+)([hms])", text.strip().lower())
    if not parts:
        raise ValueError(f"not a duration: {text!r}")
    return sum(int(amount) * _SCALE[unit] for amount, unit in parts)


def sum_sheet_worker(ctx: Context, tools, task: str, material: str) -> dict:
    """A loop-worker. Runs entirely inside its own `ctx` (the harness gave it a clean one).

    `material` is the sheet — many lines. The worker reads all of it here, in its own
    window, and returns a tiny dict. That is how it protects the main agent's context.
    """
    # gather: pull just the duration lines using the harness's grep tool (16:38).
    lines = tools["grep"](r"\d+[hms]", material)
    ctx.add(f"gathered {len(lines)} lines")

    # the verifier is written BEFORE we choose a parser (68:01). It IS the spec.
    def verify(candidate: dict) -> Report:
        fails = []
        if candidate.get("error"):
            fails.append(candidate["error"])
        elif candidate["total"] < 0:
            fails.append("negative total")
        elif candidate["count"] != len(lines):
            fails.append("did not parse every line")
        return Report(not fails, fails)

    # action: attempt 1 uses v1, any later attempt uses v2 (the loop feeds failures back).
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
