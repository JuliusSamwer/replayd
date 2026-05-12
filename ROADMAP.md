# Roadmap

Public roadmap for Replayd. Timelines are targets, not commitments. Status updates live in [GitHub Discussions](../../discussions).

## v0.1.0 — first public release (target: 8 weeks from project start)

The launch milestone. Narrow scope on purpose: deterministic counterfactual replay over a captured memory timeline, on real agent frameworks.

### Week 0 — Repo scaffolding + governance
- [x] LICENSE (Apache 2.0), NOTICE
- [x] CHARTER (invariants)
- [x] CONTRIBUTING (DCO-only)
- [x] CODE_OF_CONDUCT, SECURITY, MAINTAINERS
- [x] SPEC-GOVERNANCE + RFC template
- [x] CI skeleton (lint, test, DCO check, spec validation)
- [x] RFC-0001 skeleton

### Week 1 — RFC-0001
- [ ] AgentOp + MemoryOp schema (full draft)
- [ ] Determinism tiers (VERBATIM / ADVISORY / NONE)
- [ ] `tool.purity` attribute
- [ ] `env_cid` contract
- [ ] Arrow/Parquet wire format + BLAKE3 CAS
- [ ] OTel `gen_ai.*` mapping table
- [ ] Private review to ~6 named reviewers across Letta / Mem0 / Zep / LangChain / LlamaIndex / academia

### Week 2 — Python SDK core
- [ ] `replayd` package: `trace.session`, `memory_op` API
- [ ] BLAKE3 content-addressed store (local FS)
- [ ] Parquet event-log writer
- [ ] OpenTelemetry exporter shim
- [ ] End-to-end test with a Letta session

### Week 3 — Replay engine, verbatim mode
- [ ] DAG loader from Parquet
- [ ] Topological scheduler (anyio)
- [ ] LLM/tool cache by content-address
- [ ] Byte-equality assertions (VERBATIM tier only)
- [ ] CI gate: 10k-op fixture replays clean

### Week 4 — Counterfactual + ablation replay
- [ ] Edit-at-MemoryOp API
- [ ] Downstream dependency tracking via `inputs_cid` lineage
- [ ] Live re-execution for downstream ops; cached replay for the rest
- [ ] Ablation as degenerate edit
- [ ] Demo: edit one memory in a Letta agent, observe behavior fork

### Week 5 — Adapters
- [ ] Letta
- [ ] Mem0
- [ ] Zep
- [ ] LangGraph (checkpointer)
- [ ] LangMem
- [ ] Each adapter passes verbatim replay on a non-trivial fixture

### Week 6 — Viewer
- [ ] Next.js + DuckDB-WASM
- [ ] Memory timeline view (swimlanes per store)
- [ ] Flat indented op list (virtualized)
- [ ] Side-by-side diff view
- [ ] Loads a 100k-op trace, < 1s first paint

### Week 7 — TypeScript SDK
- [ ] `@replayd/sdk` package
- [ ] OTel JS exporter
- [ ] Adapters: openai-agents-sdk, Vercel AI SDK
- [ ] Cross-language fixture: TS-captured trace replays identically in Python engine

### Week 8 — Launch
- [ ] Conformance suite (capture + replay test vectors)
- [ ] Docs site
- [ ] v0.1.0 GitHub release
- [ ] Demo video (counterfactual replay on a Letta research agent)
- [ ] Public announcement

## v0.5 — performance + polish (rough target: +3 months)

- [ ] Rust replay engine (PyO3 + napi-rs bindings); ports for the million-op laptop replay target
- [ ] Force-directed DAG view in the viewer (dagre layout, recursive sub-agent zoom)
- [ ] Additional adapters (driven by community demand)
- [ ] S3 storage backend for the event log
- [ ] HTTP/gRPC streaming exporter (RFC-0003)

## v1.0 — production-ready, foundation-track (rough target: +9 months)

- [ ] Spec stabilized to `stable` status
- [ ] ≥3 organizationally-independent TSC members
- [ ] ≥3 conformant SDK implementations beyond the reference
- [ ] Semantic-equivalence scoring for advisory-tier replay (RFC-0007)
- [ ] Foundation submission (CNCF Sandbox or LF AI & Data), pending TSC decision

## Out of scope (explicitly, until further notice)

- Hosted SaaS offering (any commercial entity lives in a separate org per Charter I-5)
- Replay over fine-tuning loops or RL training data
- A query language over traces — DuckDB SQL is the v0 answer
- Memory-store implementation — Replayd is not a memory backend
