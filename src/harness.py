"""LAYER 3 — THE HARNESS.

The runtime every loop and every graph node executes inside. It gives each worker a
clean context, a small set of tools, and an isolation boundary — and it makes
spawning a worker cost one function call instead of a week of plumbing.

    Anthropic masterclass 04:25 — "in the harness you've got tools."
    Anthropic 80:02 — "we take care of all of this for you in the harness so you can
    think about: what sub agents do I need to spin off?"
    Anthropic 69:12 — "avoid context pollution... you'd start a new context session."
    Anthropic 16:38 — "instead now Claude just uses grep."

The one rule that makes context isolation real: a spawned worker gets a NEW, EMPTY
context. It never inherits the parent's. It reads its heavy material in its own
window and returns one small value. The parent grows by that value and nothing else.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


class BudgetExhausted(RuntimeError):
    pass


@dataclass
class Context:
    """A worker's private window. Modelled explicitly so 'don't pollute it' is code,
    not a slogan. `.size` is what you'd pay for on every turn."""
    messages: list[str] = field(default_factory=list)

    def add(self, msg: str) -> None:
        self.messages.append(msg)

    @property
    def size(self) -> int:
        return sum(len(m) for m in self.messages)


# A tool is just a named callable the harness exposes to workers (grep, etc.).
Tool = Callable[..., object]
# A worker takes (its own fresh context, tools, task, material) and returns a small value.
Worker = Callable[["Context", dict, str, str], object]


@dataclass
class Harness:
    tools: dict[str, Tool] = field(default_factory=dict)
    spawn_budget: int = 32
    events: list[str] = field(default_factory=list)
    parent: Context = field(default_factory=Context)   # the main agent's window
    _spawns: int = 0

    def spawn(self, worker: Worker, task: str, material: str) -> object:
        """Run `worker` in a FRESH context. Return only its result to the parent.

        This is the load-bearing method. Note what it does NOT do: it does not pass
        `self.parent` into the child. Forking the parent context would copy the mess
        (69:12). The child starts empty, does the reading, hands back one value.
        """
        if self._spawns >= self.spawn_budget:
            raise BudgetExhausted(f"spawn budget {self.spawn_budget} exhausted")
        self._spawns += 1

        child = Context()                       # <-- new session, NOT self.parent
        child.add(task)
        child.add(material)                     # heavy material enters the CHILD only
        before = self.parent.size
        result = worker(child, self.tools, task, material)
        self.parent.add(str(result))           # parent grows by the RESULT only
        self.events.append(
            f"spawn #{self._spawns}: child_ctx={child.size}B  parent +{self.parent.size-before}B "
            f"({task[:40]})"
        )
        return result


# ---- default tools -----------------------------------------------------------
# "Bash is what makes Claude so good" (15:52): one general tool beats N bespoke ones.
# We ship a single grep-like tool instead of a parser-tool + finder-tool + counter-tool.

def grep(pattern: str, text: str) -> list[str]:
    import re
    return [ln for ln in text.splitlines() if re.search(pattern, ln)]


def default_tools() -> dict[str, Tool]:
    return {"grep": grep}
