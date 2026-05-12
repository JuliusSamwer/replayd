---
rfc: 0001
title: AgentOp and MemoryOp — the foundational schema
status: draft
authors:
  - The Replayd Authors
shepherd: TBD
created: 2026-05-11
updated: 2026-05-11
supersedes: []
superseded_by: null
spec_version_target: 0.1.0
---

# RFC-0001: AgentOp and MemoryOp — the foundational schema

> **Status: skeleton.** This document is the placeholder for the foundational RFC. Substance lands in Week 1.

## Summary

Defines `AgentOp`, the content-addressed, OTel-compatible event record that is the unit of capture in Replayd. Defines `MemoryOp` as the first concrete subtype. Defines the wire format (Arrow IPC streams, Parquet shards), the content-address scheme (BLAKE3), the determinism tiers (`VERBATIM`, `ADVISORY`, `NONE`), and the `tool.purity` attribute that governs replay behavior of tool calls.

## Sections to draft (week 1)

1. **Motivation** — what's broken in existing tracing for agents, why memory is the wedge, why content-addressing matters for counterfactual replay.
2. **AgentOp record** — fields, types, semantics. DAG structure (`parent_op_id`, `causal_deps`).
3. **MemoryOp subtype** — kinds (`READ`, `WRITE`, `UPDATE`, `DELETE`, `REFLECT`, `FORGET`, `RETRIEVE`, `LINK`), required fields per kind, semantics.
4. **Content-addressing** — BLAKE3, blob storage layout, CAS contract.
5. **`env_cid` contract** — what must be captured to make replay deterministic: model id+version, tool catalog hashes, system prompts, sampler config, RNG seed.
6. **Determinism tiers** — `VERBATIM`, `ADVISORY`, `NONE`. Per-provider guidance. CI implications.
7. **Tool purity** — `tool.purity ∈ {pure, idempotent, impure}`. Replay semantics per tier.
8. **Wire format** — Arrow IPC for streams, Parquet (zstd-3) for shards. Schema definitions.
9. **OTel alignment** — mapping table: Replayd field → OTel `gen_ai.*` attribute.
10. **Extension points** — how additional `AgentOp` subtypes (e.g., `ToolOp`, `LLMOp`, `PlanOp`) plug in without breaking changes.

## Non-goals for this RFC

- Semantic-equivalence scoring for advisory-tier replay (deferred to RFC-0007).
- HTTP/gRPC transport for streaming traces (deferred to RFC-0003).
- Multi-tenant trace storage (deferred to RFC-0004).
- A query language over traces (deferred to RFC-0005; v0 uses DuckDB SQL directly).

## Open questions to resolve before acceptance

- Should `op_id` be ULID (sortable, 128-bit) or a UUIDv7? ULID has better human-readability; UUIDv7 has wider tooling support. Leaning ULID.
- BLAKE3 vs. SHA-256: BLAKE3 is faster, equally secure, but less ubiquitous in tooling. Leaning BLAKE3 with SHA-256 as a fallback content-address declared in the trace header.
- Should retrieval scores be in the schema or a free-form attribute bag? Leaning schema, because counterfactual replay needs to edit them.
- How are sub-agent invocations modeled — as a single `AgentOp` with a nested trace, or as a DAG edge into a separate trace? Leaning the second; trace boundaries should not align with sub-agent boundaries.
