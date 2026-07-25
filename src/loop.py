"""LAYER 1 — THE LOOP.

One worker, three parts: gather context, take action, verify the work. It repeats
until a program (the verifier) says the work is done, or a budget runs out and it
ships nothing.

    Anthropic masterclass 22:20 — "the three parts to an agent loop: first gather
    context, second taking action, and the third is verifying the work."
    Anthropic 68:01 — "the best form of verification is rule-based."

The verifier is written BEFORE the action runs. That is the whole discipline: the
loop cannot advance past a check that a human wrote first.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Report:
    """A verifier's answer. Failures are text because that text becomes the next
    attempt's context — the loop literally closes on this string."""
    passed: bool
    failures: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.passed


# An action takes (material, prior_failures) and returns a candidate result.
Action = Callable[[str, list[str]], object]
# A verifier takes a candidate result and returns a Report.
Verifier = Callable[[object], Report]


@dataclass
class LoopResult:
    accepted: bool
    value: object = None
    attempts: int = 0
    log: list[str] = field(default_factory=list)


def run_loop(
    material: str,
    act: Action,
    verify: Verifier,
    max_attempts: int = 5,
    tracer=None,
    label: str = "loop",
) -> LoopResult:
    """gather -> act -> verify -> repeat. Fails closed: no verified result, no ship.

    `tracer` is optional (observability): pass a trace.Tracer to record every attempt
    and its verdict, so a failed run can be read back instead of guessed at.
    """
    failures: list[str] = []
    log: list[str] = []
    for attempt in range(1, max_attempts + 1):
        candidate = act(material, failures)        # ACT (sees prior failures as context)
        report = verify(candidate)                 # VERIFY (rule-based, written first)
        if tracer is not None:
            tracer.emit("loop.attempt", label, attempt=attempt, passed=report.passed)
        if report.passed:
            log.append(f"attempt {attempt}: PASS")
            return LoopResult(True, candidate, attempt, log)
        failures = report.failures                 # the failure text IS the next context
        log.append(f"attempt {attempt}: FAIL ({'; '.join(report.failures)[:80]})")
    return LoopResult(False, None, max_attempts, log)
