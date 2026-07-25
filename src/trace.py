"""OBSERVABILITY — a structured trace of everything the pipeline does.

Research finding (missing pattern #3): a production loop/graph needs to be observable -
you cannot debug a run you cannot see. Anthropic's own long-running-agent guidance leans
on reading transcripts "over and over again"; that only works if the run emits a trace.

Every layer emits typed events here. The trace is plain data: print it, diff it, or
write it to JSONL and grep it later. No dependency, no daemon.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Event:
    kind: str                    # e.g. "loop.attempt", "loop.verify", "spawn", "verify", "hitl"
    label: str
    data: dict = field(default_factory=dict)


@dataclass
class Tracer:
    events: list[Event] = field(default_factory=list)

    def emit(self, kind: str, label: str, **data) -> None:
        self.events.append(Event(kind, label, data))

    def counts(self) -> dict[str, int]:
        return dict(Counter(e.kind for e in self.events))

    def to_jsonl(self) -> str:
        return "\n".join(
            json.dumps({"kind": e.kind, "label": e.label, **e.data}) for e in self.events
        )

    def render(self) -> str:
        lines = []
        for e in self.events:
            extra = "  ".join(f"{k}={v}" for k, v in e.data.items())
            lines.append(f"  [{e.kind:14}] {e.label:34} {extra}")
        return "\n".join(lines)


# A no-op tracer so callers can leave tracing off without branching everywhere.
class NullTracer(Tracer):
    def emit(self, *a, **k) -> None:  # noqa: D401
        pass
