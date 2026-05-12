# Replayd

**An open protocol and reference tooling for agent memory interpretability, with a counterfactual replay engine.**

Replayd captures what an agent remembered, when, and why — then lets you ask *"what would the agent have done if this memory said something different?"* and watch the answer play out.

> Status: pre-v0. The spec (RFC-0001) and reference implementation are under active development. Not yet ready for production use. Star and watch for the v0.1.0 release.

---

## What is this?

Modern agents (Letta, Mem0, Zep, LangGraph, LangMem, OpenAI Agents SDK, the Anthropic agent SDK) all keep some form of long-lived memory: episodic notes, summaries, retrieved facts, reflection passes. When an agent behaves unexpectedly, the question is almost never *"what did the model do?"* — it's *"what did the agent remember, and how did that memory shape the next decision?"*

Replayd is two things:

1. **A protocol.** The `AgentOp` schema — a content-addressed, OTel-compatible event log of every operation an agent performs, with `MemoryOp` as the first-class subtype. Versioned spec lives in [`/spec`](./spec). Lives separate from the implementation; designed for multiple vendors.

2. **A replay engine.** Given a captured trace, the engine can:
   - **Verbatim replay** — re-execute the agent against recorded inputs and assert outputs match. Used as a correctness gate on capture itself.
   - **Counterfactual replay** — edit one `MemoryOp` (change a value, swap retrieval results, flip a score) and re-run only the downstream operations against the live model. Unaffected operations replay from cache.
   - **Ablation replay** — drop a `MemoryOp` entirely. The agent-world analog of an activation ablation study.

The wedge is **memory**. The architecture is general: `MemoryOp` is one subtype of `AgentOp` from commit one.

## Why a new project?

Existing tracing tools (LangSmith, Langfuse, Helicone, Phoenix) capture *what happened*. None let you ask *what would have happened differently*. Existing memory layers (Mem0, Zep, Letta, LangMem) expose *what's stored*. None expose the causal chain from memory state to agent behavior in a way you can perturb.

Replayd is built on three opinions:

- **The spec must be vendor-neutral.** Apache 2.0, DCO sign-off, governance designed to be CNCF-track. The commercial entity (if and when one exists) is one of N vendors on the open standard, never its gatekeeper. See [`CHARTER.md`](./CHARTER.md).
- **Replay must be deterministic where the provider supports it, and honest where it doesn't.** Determinism tiers (`VERBATIM`, `ADVISORY`, `NONE`) are part of the spec, not a footnote. See RFC-0001 §6.
- **OpenTelemetry's GenAI semantic conventions are the foundation.** Replayd is a *profile* of OTel, not a parallel system. Anyone already emitting OTel GenAI spans gets Replayd by adding one exporter.

## Status

| Milestone | Status |
|---|---|
| RFC-0001 (AgentOp + MemoryOp schema) | Drafting |
| Python SDK | Pre-alpha |
| Replay engine — verbatim mode | Not started |
| Replay engine — counterfactual mode | Not started |
| Adapters (Letta, Mem0, Zep, LangGraph, LangMem) | Not started |
| Viewer | Not started |
| TypeScript SDK | Not started |
| Conformance suite | Not started |

See [`spec/rfcs/`](./spec/rfcs) for the current spec drafts.

## Repo layout

```
spec/        RFC-style specification. No code. Versioned.
sdk/         Reference SDKs. Python first, TypeScript second.
engine/      Replay engine. Python for v0; Rust port planned for v0.5.
adapters/    Framework integrations (Letta, Mem0, Zep, LangGraph, ...).
viewer/      Trace viewer (Next.js + DuckDB-WASM).
examples/    Runnable end-to-end demos.
docs/        Conceptual docs and tutorials.
```

## Contributing

Replayd accepts contributions under the [Developer Certificate of Origin](https://developercertificate.org/) (DCO). No CLA. See [`CONTRIBUTING.md`](./CONTRIBUTING.md).

Spec changes go through the RFC process. See [`SPEC-GOVERNANCE.md`](./SPEC-GOVERNANCE.md) and [`spec/rfcs/0000-template.md`](./spec/rfcs/0000-template.md).

## License

Apache License, Version 2.0. See [`LICENSE`](./LICENSE).
