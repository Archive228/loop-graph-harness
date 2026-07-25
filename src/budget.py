"""COST DISCIPLINE and the fan-out decision rule.

Research findings (verified):
  - Multi-agent orchestration uses 3-10x more tokens than a single agent for equivalent
    tasks (Anthropic, "Building Multi-Agent Systems: When and How"), ~15x in the
    research-system post.
  - 41-86.7% task failure across 7 SOTA open-source multi-agent frameworks
    (Cemri et al., "Why Do Multi-Agent LLM Systems Fail?", NeurIPS 2025, arXiv:2503.13657).
  - Anthropic's foundational guidance: "find the simplest solution possible, and only
    increase complexity when needed... only when it demonstrably improves outcomes."

So a graph is NOT a default. `advise_fanout` encodes the when-it-helps boundary as a
decision rule you can actually call, instead of reaching for sub-agents by reflex.
"""
from __future__ import annotations

from dataclasses import dataclass

# Anthropic's reported multiplier range for multi-agent vs single-agent, same task.
FANOUT_TOKEN_MULTIPLIER = (3, 10)


@dataclass
class Advice:
    mode: str            # "single" or "fanout"
    reason: str


def advise_fanout(
    n_slices: int,
    parallelizable: bool,
    exceeds_one_context: bool,
    high_value: bool,
) -> Advice:
    """Decide single-agent vs graph, per the verified when-it-helps boundary.

    Fan out ONLY when the work is genuinely parallel AND (it overflows one context
    window OR it is high-value enough to pay 3-10x tokens). Otherwise a single grounded
    loop wins - especially for code, which needs shared context and has many
    inter-agent dependencies (Anthropic: multi-agent is "not a good fit" there).
    """
    if n_slices <= 1:
        return Advice("single", "one slice - nothing to parallelize")
    if not parallelizable:
        return Advice("single", "slices depend on each other - shared context beats hand-offs")
    if not exceeds_one_context and not high_value:
        return Advice("single", "fits one context and not high-value - 3-10x tokens isn't justified")
    lo, hi = FANOUT_TOKEN_MULTIPLIER
    return Advice("fanout", f"parallel + (overflow or high-value) - worth the {lo}-{hi}x token cost")


@dataclass
class CostMeter:
    """A proxy cost meter. We can't bill real tokens offline, so we count context bytes
    moved and spawns - enough to make the 3-10x overhead visible and to fail closed on a
    ceiling instead of running an unbounded (and unbounded-cost) loop."""
    byte_budget: int = 1_000_000
    _bytes: int = 0
    _spawns: int = 0

    def charge(self, nbytes: int) -> None:
        self._bytes += nbytes

    def spawn(self) -> None:
        self._spawns += 1

    @property
    def over(self) -> bool:
        return self._bytes > self.byte_budget

    def report(self) -> str:
        return f"cost: {self._bytes}B across {self._spawns} spawns (budget {self.byte_budget}B)"
