# `researcher` — Reference Agent for Replayd

A small research-assistant agent built end-to-end on Replayd. The goal of this example is twofold:

1. **Demonstrate the capture path.** A realistic agent — multi-step retrieval, reflection, contradiction handling, forgetting — captured as `MemoryOp` records via the Replayd SDK with zero custom schema.
2. **Demonstrate counterfactual replay.** Given the captured trace, edit one memory and watch the engine identify which downstream operations diverge. This is the launch demo.

The agent is **not** a wrapper around any commercial framework. It's a reference implementation of the architecture below, designed to show that Replayd's `MemoryOp` substrate is rich enough to express the current state of agent memory research.

## Memory architecture

Built on five peer-reviewed anchors and two engineering patterns:

| Component | Anchor | Year |
|---|---|---|
| Three-store taxonomy (working / episodic / semantic) | CoALA (Sumers & Yao) | ACL 2024 |
| Multi-signal retrieval (recency + importance + relevance) | Generative Agents (Park et al.) | UIST 2023 |
| Temporal bi-validity (`valid_from`, `superseded_at`) | Zep / Graphiti (Rasmussen et al., arXiv:2501.13956) | Jan 2025 |
| Hierarchical event boundaries (fine + scene-level) | Hierarchical Episodic Memory (ICLR openreview lHQAXe7kgx) | 2025 |
| Benchmark / session shape | Mem0 (Chhikara et al.) | ECAI 2025 |
| REFLECT as a control action (not a cron) | MemR³ (arXiv:2512.20237) | Dec 2025 |
| Layered FORGET (tombstone-propagation through derived layers) | SSGM (arXiv:2603.11768) | 2026 |

Every component is expressed entirely as `MemoryOp` records from RFC-0001. There are no agent-specific schema extensions.

### Why this is universal

The architecture covers what every major commercial memory layer does:

- **Letta** = our `working` + `episodic` with a self-edit policy.
- **Mem0** = our reflection-as-extraction, with `RETRIEVE` as auto-augmentation.
- **Zep** = our temporal bi-validity + `LINK` graph (directly modeled on Graphiti).
- **LangMem** = a thin layer; trivially mappable.

So performance on this reference architecture transfers — Replayd's spec is the common substrate.

## Quickstart

```sh
# 1. Install the example (editable mode against the local SDK + engine):
uv sync --all-extras --dev

# 2. Pull the model (one-time, ~5 GB):
ollama pull qwen2.5:7b-instruct

# 3. Run the baseline:
uv run python -m researcher.demo_baseline

# 4. Run the counterfactual demo:
uv run python -m researcher.demo_counterfactual
```

The baseline writes a trace to `./traces/baseline/`. The counterfactual demo edits one of the captured memories and prints a side-by-side diff of which operations diverge under the edit.

## What the agent does

Given a research question, the agent loop is roughly:

1. **Retrieve** relevant memories via multi-signal scoring across episodic + semantic, expanded one hop through the LINK graph.
2. **Plan** the next step (read a source, ask a sub-question, synthesize).
3. **Act** — call a mocked-but-realistic search tool. (Mocked so the demo is deterministic; replace with a real tool by wiring a different `tools.SearchTool`.)
4. **Write** observations to episodic memory. Assign importance.
5. **Reflect** when triggered: either a fixed cadence or `MemR³`-style on evidence gaps and contradictions. Reflection generates semantic memories and `LINK` ops.
6. **Forget** episodic memories whose `importance × recency_factor` falls below a threshold; tombstone propagates to derived semantic memories that referenced them.
7. **Repeat** until the agent's planner signals "done."

Every step produces one or more captured `MemoryOp` records via `replayd.memory_op.*`.

## Limits of this v0 demo

Honest scope cuts:

- The search tool is mocked with a canned KB. Real web search adds determinism noise that's out of scope here.
- LLM ops are marked `ADVISORY` tier. With Ollama defaults, the model is non-deterministic between runs. For `VERBATIM` replay, swap Ollama for vLLM with a fixed seed (documented but not the default).
- No formal LoCoMo evaluation. The agent's session shape is modeled on it, but running the full benchmark is out of v0 scope.

## License

Apache 2.0, same as the rest of Replayd.
