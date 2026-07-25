"""EVALS and GRADER CALIBRATION.

Research finding (missing pattern #1 & #2): a verifier you never audit is a liability.

  - "LLM-based rubrics should be frequently calibrated against expert human judgment."
    (Anthropic, "Demystifying Evals for AI Agents")
  - Rule-based graders are "Brittle to valid variations that don't match expected
    patterns exactly" (same source) - so a rule-first design has FALSE-NEGATIVE risk you
    must measure, not assume away.
  - "Every verifier we can build is only a proxy for human intent," and the gap "widens
    under optimization" - reward hacking is "an inevitable consequence of sustained
    optimization," not a bug to patch (Wang et al. (Qwen Team), "The Verification Horizon",
    arXiv:2606.26300, 2026).

Calibration = run your grader against human-labelled cases and measure agreement. A grader
that disagrees with humans is not a verifier, it's a random number generator with a
plausible face. This module makes that measurable in ~40 lines.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

# A labelled case: (input, human_verdict) where human_verdict is True = "acceptable".
Labelled = tuple[str, bool]


@dataclass
class Calibration:
    agreement: float                 # fraction where grader == human
    false_negatives: list[str]       # human said OK, grader rejected (brittleness)
    false_positives: list[str]       # human said bad, grader accepted (blind spot)

    def trustworthy(self, threshold: float = 0.9) -> bool:
        return self.agreement >= threshold


def calibrate(grader: Callable[[str], bool], cases: list[Labelled]) -> Calibration:
    """Measure a grader against human labels. This is the audit the repo used to skip."""
    ok = 0
    fn: list[str] = []
    fp: list[str] = []
    for text, human in cases:
        verdict = bool(grader(text))
        if verdict == human:
            ok += 1
        elif human and not verdict:
            fn.append(text)            # brittle: rejected valid work
        else:
            fp.append(text)            # blind: accepted bad work
    return Calibration(ok / len(cases) if cases else 0.0, fn, fp)
