"""LAYER 2 — THE GRAPH.

Several loop-workers, fanned out and back. The main agent hands each worker one slice,
they run their loops in their own contexts (via the harness), and return small results.
Then a separate adversarial node checks the merged result — in a fresh window, with no
loyalty to the work that produced it.

    Anthropic masterclass 79:12 — "multiple read sub agents going on at the same time...
    read and summarize sheet one, sheet two, sheet three... then they return their
    results, and the agent maybe spins off more sub agents again."
    Anthropic 78:52 — "spin up three sub agents to do this task."
    Anthropic 67:25 — "an adversarial one... no sympathetic relationship with the work
    already done."
    Anthropic 69:04 — "sub agents to check the work of the main agent."

A graph node IS a loop; the graph is only the wiring. That is why loop, graph, and
harness are one stack and not three rival disciplines.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .harness import Context, Harness


@dataclass
class GraphResult:
    merged: object
    parts: list[object]
    verified: bool
    notes: list[str] = field(default_factory=list)


def fan_out(harness: Harness, worker, items: list[tuple[str, str]]) -> list[object]:
    """One loop-worker per (task, material). Each runs in its own clean context.

    Sequential here for a deterministic, offline demo; in a real harness these run in
    parallel — which is exactly the part the harness solves for you (78:37: 'bash
    becomes very complex... race conditions... we've solved there').
    """
    return [harness.spawn(worker, task, material) for task, material in items]


def adversarial_verify(harness: Harness, artifact: object, rules: Callable[[object], list[str]]) -> bool:
    """Spawn a checker into a FRESH context that only sees the artifact + the rules.

    It never sees how the artifact was produced, so it has nothing to defend. This is
    the same clean-context rule as harness.spawn — verification and isolation are the
    same idea twice.

    Verifier-hardening note (research finding): every verifier is only a PROXY for intent
    and gets gamed under optimization pressure (arXiv:2606.26300). So the strongest gate
    is not one clever check but DIVERSE signals: a deterministic `rules` pass here PLUS,
    where it matters, an independent model check. This node is the independent-signal half.
    """
    def checker(ctx: Context, tools, task, material) -> str:
        # `material` here is the artifact only — no worker reasoning, no history.
        broken = rules(artifact)
        return "REJECT: " + "; ".join(broken) if broken else "ACCEPT"

    verdict = harness.spawn(checker, task="adversarially verify the merged result",
                            material=repr(artifact))
    ok = str(verdict).startswith("ACCEPT")
    harness.tracer.emit("verify", "adversarial", accepted=ok)
    return ok


# A human-in-the-loop gate. Default auto-approves so the demo stays offline; a real
# system plugs a person in here for high-stakes or irreversible steps.
Approver = Callable[[object], bool]


def hitl_checkpoint(harness: Harness, artifact: object, approve: Approver | None = None) -> bool:
    """Pause for human approval before a consequential accept.

    Research finding (missing pattern #5): autonomous loops need human checkpoints for
    high-stakes or irreversible actions. `approve` defaults to auto-yes for the offline
    demo; pass a real callback (a prompt, a Slack approve button, a ticket) in production.
    """
    decision = True if approve is None else bool(approve(artifact))
    harness.tracer.emit("hitl", "checkpoint", auto=(approve is None), approved=decision)
    return decision
