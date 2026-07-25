# The talks this repo implements

Two Anthropic sources. Every quote below is verbatim from the transcript, cleaned only of
auto-caption stutters and filler (`like`, `uh`, duplicated words; the captioner hears
"Claude" as "Cloud"). Timecodes point at where the line is spoken, so each maps to a clip.

- **A** — Anthropic agent-building masterclass, 1h52m (`OZ9NhFwVCtQ`)
- **B** — Anthropic, "How Claude Code works" — youtube.com/watch?v=6bs5b4FltCU

---

## Map: line → file

| MM:SS | src | quote | where it lives |
|---|---|---|---|
| **22:20** | A | "the three parts to an agent loop: first gather context, second taking action, and the third is verifying the work." | `src/loop.py::run_loop` — the three steps, in order |
| **00:37** | B | "Finally, it verifies those results... and if they don't, Claude runs the loop again until the results are complete and verifiable." | `src/loop.py` — repeat-until-verified |
| **68:01** | A | "the best form of verification is rule-based." | `src/workers.py::verify` — a rule check, written before the parser is chosen |
| **10:35** | Karpathy* | models are "jagged"... "rougher on the edges" | `src/workers.py::_parse_v1` — exactly right on single-unit entries, silently wrong on multi-unit ones |
| **79:12** | A | "multiple read sub agents... sheet one, sheet two, sheet three... then they return their results, and the agent maybe spins off more sub agents again." | `src/graph.py::fan_out` |
| **78:52** | A | "spin up three sub agents to do this task." | `src/demo.py` — three sheets fanned out |
| **67:25** | A | "an adversarial one... no sympathetic relationship with the work already done." | `src/graph.py::adversarial_verify` — fresh context, artifact only |
| **69:04** | A | "sub agents to check the work of the main agent." | `src/graph.py::adversarial_verify` |
| **04:25 / 04:56 / 05:46** | A | "in the harness you've got tools... tools you run in a loop... research, compacting, hooks, memory — around the harness as well." | `src/harness.py::Harness` — tools + runtime |
| **69:12** | A | "avoid context pollution... you'd start a new context session." | `src/harness.py::spawn` — child gets a NEW `Context`, never the parent's |
| **80:02** | A | "we take care of all of this for you in the harness so you can think about: what sub agents do I need to spin off?" | `src/harness.py::spawn` — one call hides the plumbing |
| **16:38** | A | "instead now Claude just uses grep." | `src/harness.py::grep` — one general tool, not N bespoke ones |
| **14:17** | A | "the last layer is sandboxing... someone has maliciously taken over your agent — what can it actually do?" | `README.md` honest limits — where the container boundary goes |
| **78:37** | A | "running parallel sub agents... bash becomes very complex... race conditions... we've solved there." | `src/graph.py::fan_out` docstring — why real parallelism is the harness's job |

\* Karpathy, "From Vibe Coding to Agentic Engineering" (`96jN2OCOfLs`), 10:35 — used only to
name the jaggedness the demo reproduces; not required to run anything.

---

## The one idea

A **loop** is one worker that can't ship what a program hasn't approved. A **graph** is
several of them, fanned out, with a checker that has no loyalty to the work. A **harness**
is the runtime that makes spawning either one cost a single call — and that keeps each
worker's context clean so the main agent never drowns in what its workers had to read.

Three names. One stack. You build it bottom-up, and `./run.sh` proves it runs.
