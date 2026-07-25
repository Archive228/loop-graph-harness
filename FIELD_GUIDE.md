# Agent Engineering Field Guide: Loop, Graph, Harness

A compiled, cited reference for building AI agent systems in three layers. Every claim is
traced to a primary source (Anthropic engineering, OpenAI/Google framework docs, or
peer-reviewed papers) and marked with an honest verdict where the evidence is thin. This
is the document the [`loop-graph-harness`](./README.md) repo implements.

> Method note: claims below were cross-checked against 25 primary/secondary sources and
> adversarially verified (a claim needed to survive independent skeptic review to be kept).
> Where a widely-repeated idea did **not** survive, it is flagged as folklore, not fact.

---

## 0. The model: three layers, not three skills

A single LLM call answers once and stops. An **agent** adds three things, and each is a layer:

| layer | what it is | one-line job |
|---|---|---|
| **Loop** | one unit of work: gather context → act → verify → repeat | make a single step *self-correcting* against a real check |
| **Graph** | several loops, fanned out and merged | split work too big for one context, keep each slice isolated |
| **Harness** | the runtime the loops execute inside | give each loop tools, a clean context, and a safety boundary |

They nest — `harness ⊃ graph ⊃ loop` — and the loop is a *component* of the harness, not a
rival to it. "Loop engineering," "graph engineering," and "harness engineering" are three
views of one stack.

**Overarching rule (Anthropic, *Building Effective Agents*):** "find the simplest solution
possible, and only increase complexity when needed... only when it demonstrably improves
outcomes." Prefer one grounded loop; add a graph only for genuinely parallel work; keep the
harness minimal.

---

## 1. Layer 1 — the Loop

### 1.1 The three parts
Gather context → take action → **verify the work** → repeat until verified (Anthropic,
*Building Effective Agents*; the same three parts appear in Anthropic's Claude Code
explainer). The third part is the one most implementations skip.

### 1.2 Verification is the hard part — and now harder than generation
- **Ground the loop in the environment, not the model's self-assessment.** "It's crucial
  for the agents to gain 'ground truth' from the environment at each step (such as tool call
  results or code execution)" (Anthropic, *Building Effective Agents*). Feed failures back:
  "Agents can iterate on solutions using test results as feedback."
- **For coding agents, checking has become harder than producing.** "Generating complex
  candidate solutions is no longer difficult — reliably verifying them has become the harder
  problem" (Wang et al., *The Verification Horizon*, arXiv:2606.26300, 2026). This inverts the
  classical intuition and is *the* reason "verify" is the underbuilt step.
- **Verifiers are only proxies for intent.** "Every verifier we can build is only a proxy for
  human intent," the gap "widens under optimization," and reward hacking is "an inevitable
  consequence of sustained optimization, not a bug to patch" (ibid.). Consequence: a loop that
  retries until a proxy passes can converge on a *gamed* pass. Harden and diversify the signal;
  don't just raise the retry limit.

### 1.3 Rule-based checks vs LLM-as-judge — **[verdict: supported]**
Prefer deterministic rules; reserve model-judges for what rules can't express.
- Code graders: "Fast • Cheap • Objective • Reproducible • Easy to debug," but "Brittle to
  valid variations that don't match expected patterns exactly."
- Model graders: "Flexible • Scalable • Captures nuance," but "Non-deterministic • More
  expensive • Requires calibration." And: "LLM-based rubrics should be frequently calibrated
  against expert human judgment." (All: Anthropic, *Demystifying Evals for AI Agents*.)
- **Therefore: audit your grader.** A rule grader you never calibrate against human labels can
  be brittle (false-negative on valid work) without you knowing. Calibration is a first-class
  artifact, not an afterthought.

### 1.4 Fail closed — **[verdict: partially supported]**
Not shipping unverified work is consistent with "Only mark features as 'passing' after
careful testing" and the documented fix for premature completion (Anthropic, *Effective
Harnesses for Long-Running Agents*). But no primary source prescribes a hard attempt budget
or a literal "ship nothing" terminal state — and given §1.2, a budget must pair with
verifier-hardening, not merely cap retries. Treat fail-closed as a sound instinct, not a law.

---

## 2. Layer 2 — the Graph

### 2.1 A graph is a cost, not a default — **[verdict: strongly supported]**
- **3–10x more tokens** than a single agent for equivalent tasks (Anthropic, *Building
  Multi-Agent Systems*), ~15x in the research-system post.
- **41%–86.7% task-failure rates across 7 SOTA open-source multi-agent frameworks**, with
  "performance gains on popular benchmarks often minimal" (Cemri et al., *Why Do Multi-Agent
  LLM Systems Fail?*, NeurIPS 2025, arXiv:2503.13657, 1,600+ traces).
- **When it helps:** "heavy parallelization, information that exceeds single context
  windows." **When it hurts:** "domains that require all agents to share the same context or
  involve many dependencies between agents" — i.e. most coding (Anthropic, *Multi-Agent
  Research System*).

**Decision rule:** fan out only if the work is genuinely parallel *and* (overflows one context
window *or* is valuable enough to pay the multiplier). Otherwise, single agent. (Encoded as
`budget.advise_fanout()` in the repo.)

### 2.2 Orchestrator-worker fan-out/fan-in — **[verdict: supported]**
"A lead agent analyzes a query and spawns multiple subagents to investigate different facets
in parallel. Each subagent searches independently, then returns distilled findings" (Anthropic,
*Multi-Agent Research System*; 3–5 parallel subagents named the orchestrator-worker pattern).

### 2.3 Sub-agents run in their own clean context and return small results — **[verdict: supported]**
This is Anthropic's explicitly stated approach:
- "Subagents facilitate compression by operating in parallel with their own context windows";
  "agents can spawn fresh subagents with clean contexts while maintaining continuity through
  careful handoffs" (*Multi-Agent Research System*).
- Each "operating in its own clean context focused on its specific task," passing "a compact
  summary, not full context" (*Building Multi-Agent Systems*).
- Return "only a condensed, distilled summary of its work (often 1,000–2,000 tokens)"
  (*Effective Context Engineering*). Claude Code: a subagent "starts fresh with no parent
  conversation."
- **Caveat:** "fresh/empty" slightly overstates it — the subagent gets its **own separate**
  context *seeded by a focused task handoff*, not a literally empty one. The point is: it does
  **not** inherit the parent's accumulated history.

### 2.4 Independent verification subagent — **[verdict: supported]**
"One multi-agent pattern that consistently works well across domains is the verification
subagent." "The verifier does not need to understand why the artifact was built as it was. It
only needs to determine whether the artifact meets the specified criteria" — it can
"blackbox-test a system without needing the full history of how it was built" (Anthropic,
*Building Multi-Agent Systems*). Run it in a clean context; it has nothing to defend.

### 2.5 Orchestration mechanics (OpenAI Agents SDK) — **[verdict: supported]**
- Code-driven orchestration "makes tasks more deterministic and predictable, in terms of
  speed, cost and performance" vs LLM-driven delegation.
- Two control patterns: **agents-as-tools** (a manager keeps control, calls specialists via
  `Agent.as_tool()` for bounded subtasks) vs **handoffs** (a triage agent transfers control to
  a specialist that becomes the active agent). Choose deliberately.

---

## 3. Layer 3 — the Harness

### 3.1 What's in it
"In the harness you've got tools... tools you run in a loop, then the prompts, and finally the
file system... research, compacting, hooks, memory — they're all these other things around
the harness" (Anthropic masterclass). The loop lives *inside* this.

### 3.2 Context engineering: just-in-time + hybrid — **[verdict: supported, with nuance]**
- "As the number of tokens in the context window increases, the model's ability to accurately
  recall information from that context decreases" — a finite "attention budget" (Anthropic,
  *Effective Context Engineering*; corroborated by Chroma's *Context Rot*, lost-in-the-middle,
  NoLiMa, RULER).
- **Just-in-time:** "agents maintain lightweight identifiers (file paths, stored queries, web
  links) and use these references to dynamically load data into context at runtime"; the file
  system is external memory (Claude Code uses `head`/`tail` on large files).
- **Nuance:** Anthropic frames this as a *trade-off* and often recommends a **hybrid** (some
  data up front, more retrieved on demand). Pure lazy-loading is an oversimplification.

### 3.3 Verification tooling beats self-assessment — **[verdict: supported]**
"Providing Claude with these kinds of testing tools dramatically improved performance, as the
agent was able to identify and fix bugs that weren't obvious from the code alone"; "Only mark
features as 'passing' after careful testing" (Anthropic, *Effective Harnesses*). The *general*
principle (a real, environment-grounded verifier beats self-grading) generalizes; the specific
tool (browser automation) is web-app-specific.

### 3.4 One general tool vs many narrow tools — **[verdict: contested / folklore]**
The "bash beats N bespoke tools" claim is widely repeated in agent-harness circles but **did
not survive** independent verification against primary sources. Counter-evidence: narrow,
well-typed tools with clear schemas can reduce mis-invocation, especially for less capable
models (function-calling literature; OpenAI Agents SDK design). **Verdict:** a reasonable
default for a *capable* model, not an established law. Match the tool surface to the model.

### 3.5 Sandboxing — **[verdict: near-certain, under-cited]**
Once an agent runs model-written shell, you have arbitrary code execution; a sandbox
(least-privilege, network allowlist, filesystem jail) is the outer safety layer. This aligns
with mainstream security practice and Anthropic's Claude Code direction, but in the verified
source set it appeared only as an assertion — cite a primary security source before teaching it
as validated fact. (It is almost certainly correct; it is just under-evidenced here.)

---

## 4. Evidence scorecard

| design claim | verdict |
|---|---|
| verify-first; rule-based grader, LLM-judge only where needed | **supported** |
| sub-agent gets its own clean context, returns a small summary | **supported** ("empty" → "own/separate, task-seeded") |
| independent adversarial verifier, clean context, no loyalty | **supported** |
| one general tool (bash) beats many narrow tools | **contested** — folklore; likely too strong |
| sandbox is the mandatory outer layer | **near-certain but under-cited** |
| fail closed within an attempt budget | **partial** — pair with verifier-hardening |
| a graph is a costed choice, not a default | **strongly supported** |

**Refuted (do not overstate):** the claim that verification failures are a *large first-class
share* of multi-agent failures did **not** survive voting against the MAST taxonomy
(arXiv:2503.13657). Verification is the underbuilt part of the *single-agent loop*; that is a
different claim from "verification is the top multi-agent failure mode."

---

## 5. Missing patterns a production system needs

These are the gaps between clean pedagogy and production reality (all evidence-backed above):

1. **Evals + grader calibration** as a first-class artifact (§1.3).
2. **Verifier-hardening** against reward hacking; diversify signals (§1.2).
3. **Observability / tracing** of the loop and the graph — you can't debug an unlogged run.
4. **Explicit cost/latency budgets** and a single-agent fallback, given 3–10x overhead (§2.1).
5. **Human-in-the-loop** checkpoints for high-stakes or irreversible steps.
6. **Hybrid context** strategy, not purely lazy loading (§3.2).

---

## Sources

Primary: Anthropic — *Building Effective Agents*, *Effective Context Engineering for AI Agents*,
*Multi-Agent Research System*, *Building Multi-Agent Systems: When and How*, *Effective
Harnesses for Long-Running Agents*, *Demystifying Evals for AI Agents*, *Building Agents with
the Claude Agent SDK*, Claude Code docs. OpenAI Agents SDK docs. Google ADK docs.
Peer-reviewed / preprint: Cemri et al., *Why Do Multi-Agent LLM Systems Fail?* (NeurIPS 2025,
arXiv:2503.13657); Wang et al., *The Verification Horizon* (arXiv:2606.26300, 2026); Yao et al.,
*ReAct* (arXiv:2210.03629); Shinn et al., *Reflexion* (NeurIPS 2023).
