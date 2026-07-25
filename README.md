# loop-graph-harness

**A working agent pipeline in three layers you build bottom-up: a loop, a graph of loops, and the harness they run in.**

Clone it, run it, read ~300 lines, and you have the whole stack that the niche keeps
splitting into three separate "engineering" disciplines. It's one stack.

**The reference this repo implements: [FIELD_GUIDE.md](FIELD_GUIDE.md)** — a compiled, cited
field guide to the loop/graph/harness model, with an honest verdict on every claim.

```bash
git clone https://github.com/Archive228/loop-graph-harness
cd loop-graph-harness
./run.sh          # no install, no API key, no network
```

```
FAN-OUT DECISION: FANOUT - parallel + (overflow or high-value) - worth the 3-10x token cost
  (total material to process: 25,997 bytes across 3 sheets)

LOOP results (one worker per sheet):
  PASS  sheet-A: builds      total=9210000s  attempts=2  <- attempt 1 undercounted a multi-unit entry, loop retried
  PASS  sheet-B: tests       total=6315000s  attempts=2  <- attempt 1 undercounted a multi-unit entry, loop retried
  PASS  sheet-C: deploys     total=7500000s  attempts=1

HARNESS event log (each child holds KILObytes; the parent grows by BYTES):
  spawn #1: child_ctx=8544B   parent +73B (sum sheet: sheet-A: builds)
  spawn #2: child_ctx=10043B  parent +72B (sum sheet: sheet-B: tests)
  spawn #3: child_ctx=7545B   parent +74B (sum sheet: sheet-C: deploys)
  spawn #4: child_ctx=106B    parent +6B  (adversarially verify the merged result)

GRAPH merge: {'grand_total_seconds': 23025000, 'sheets': 3, 'expected_sheets': 3}
INDEPENDENT verify (fresh context): ACCEPTED
GRADER CALIBRATION: 100% agreement with human labels | trustworthy=True

ISOLATION: 25,997 bytes of sheets processed, but the main agent's context is 225 bytes
  -> 115x smaller than the raw material. Only distilled results crossed the boundary.
```

---

## The three layers

Built from two Anthropic talks. Every design choice traces to a timestamped line —
see [LECTURE.md](LECTURE.md) for the full map.

### Layer 1 — the loop (`src/loop.py`)
One worker: **gather → act → verify → repeat**, until a program says it's done.

> "the three parts to an agent loop: first gather context, second taking action, and the third is verifying the work." — masterclass **22:20**

The verifier is written *before* the action — a golden total, known before any parser
exists. The loop cannot advance past it. The demo is honest: attempt 1 uses a parser with
a real, common bug (reads only the *first* unit of each entry), so it is exactly right on
single-unit sheets and silently returns a **wrong value** on multi-unit ones — no
exception, just a plausible wrong number that review would miss. The golden-total verifier
catches the mismatch, the
loop retries. That's the "jagged edge" (**Karpathy 10:35**) as a real, reproducible bug.

### Layer 2 — the graph (`src/graph.py`)
Several loop-workers, fanned out and back, plus an adversarial checker.

> "read and summarize sheet one, sheet two, sheet three... then they return their results, and the agent maybe spins off more sub agents again." — **79:12**

A graph node *is* a loop; the graph is only the wiring. The adversarial verifier runs in
a fresh context and sees only the artifact — no loyalty to the work (**67:25**).

### Layer 3 — the harness (`src/harness.py`)
The runtime everything executes inside: clean-context `spawn()`, one general tool instead
of many, a spawn budget.

> "we take care of all of this for you in the harness so you can think about: what sub agents do I need to spin off?" — **80:02**

The one rule that makes context isolation real: **a spawned worker gets a new, empty
context — it never inherits the parent's** (**69:12**: "you'd start a new context session").
The parent grows by the *result*, not the material. The run above proves it with a real
ratio: **~26,000 bytes** of sheets are fanned through the workers, but the main agent's
context ends at **225 bytes** — 115x smaller — because each worker held its own kilobytes
and handed back only a small total.

---

## The shape

```
HARNESS  (src/harness.py)   ── clean-context spawn, tools, sandbox boundary, cost meter, tracer
  └── GRAPH  (src/graph.py) ── fan-out N workers, collect, adversarial verify, HITL checkpoint
        └── LOOP (src/loop.py) ── gather → act → verify → repeat
              worker (src/workers.py) ── the honest, jagged demo task

  budget.py  ── the fan-out DECISION rule (graph is a cost, not a default) + cost ceiling
  trace.py   ── structured observability of every attempt / spawn / verify / checkpoint
  evals.py   ── grader calibration: audit the verifier against human labels
```

## Validated against the literature

Every design choice below was cross-checked against primary sources (Anthropic engineering
posts, OpenAI/Google framework docs, and peer-reviewed papers). Verdicts are honest:

| choice | verdict | source |
|---|---|---|
| verify-first; rule-based grader, LLM-judge only where needed | **supported** | Anthropic, *Demystifying Evals* |
| sub-agent gets its own clean context, returns a small summary | **supported** | Anthropic, *Multi-Agent Research System* / *Context Engineering* |
| independent adversarial verifier, no loyalty to the work | **supported** | Anthropic, *Building Multi-Agent Systems* |
| one general tool (bash) beats many narrow tools | **contested** — narrow typed tools can cut mis-invocation | flagged as folklore; no primary source survived review |
| sandbox is the mandatory outer layer | **near-certain, uncited here** | mainstream security practice; add a primary cite before teaching as fact |
| fail closed on budget | **partial** — pair with verifier-hardening, not just retry limits | Anthropic *Effective Harnesses*; Wang et al. (Qwen Team), *The Verification Horizon* |

Two findings shaped the upgrades above:

- **Verification is now *harder* than generation** for coding agents (Wang et al. (Qwen Team), arXiv:2606.26300),
  and every verifier is only a *proxy* for intent that gets gamed under optimization. So
  `evals.py` audits the grader and `graph.py` documents diversified signals — a retry budget
  alone is not enough.
- **Multi-agent is costly and failure-prone**: 3–10× tokens (Anthropic) and 41–86.7% task
  failure across 7 SOTA frameworks (Cemri et al., NeurIPS 2025, arXiv:2503.13657). So
  `budget.advise_fanout()` makes the graph a *decision*, not a reflex — single-agent is the
  default, fan-out is earned.

Full method and per-claim verdicts are in [FIELD_GUIDE.md](FIELD_GUIDE.md).

## Tests

```bash
python3 -m unittest discover -s tests -v    # 18 tests
```

They pin the **pipeline**, not the numbers: the loop really fails attempt 1 and recovers, the
harness never leaks a full sheet into the parent context, the adversarial verifier can reject
a bad merge, the fan-out rule prefers single-agent when a graph isn't justified, the cost
ceiling fails closed, and grader calibration catches a brittle false-negative.

## Honest limits

- The generator is **scripted**, so the whole thing runs offline and deterministically.
  Swap `src/workers.py`'s `act` for a real model call and nothing else changes — the loop,
  graph, and harness don't know or care what produced the candidate.
- `spawn()` runs workers in-process. That models isolation; it doesn't enforce it. For real
  model output, put the worker behind a container/VM — the harness is where that boundary
  goes (**14:17**, sandboxing as "the last layer").
- Fan-out is sequential here for a deterministic demo. Real parallelism is the hard part the
  harness exists to solve (**78:37**).

## License

MIT — all code original, nothing vendored.
