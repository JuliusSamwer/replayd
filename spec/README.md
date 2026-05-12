# Replayd Specification

This directory contains the normative specification for Replayd. It is the load-bearing artifact of the project (see [`../CHARTER.md`](../CHARTER.md) invariant I-1).

## Structure

- [`rfcs/`](./rfcs) — versioned proposals. Each RFC is a self-contained markdown document with frontmatter.
- [`conformance/`](./conformance) — test vectors and conformance criteria. Any implementation claiming to implement a given spec version must pass the corresponding vectors.
- `VERSION` — the current spec version (semver).

## Current state

The spec is **pre-v0**. RFC-0001 (the foundational `AgentOp` + `MemoryOp` schema) is in draft. No portion of the spec is yet `stable`.

## Reading order

For new readers:

1. [`../CHARTER.md`](../CHARTER.md) — invariants and project posture.
2. [`../SPEC-GOVERNANCE.md`](../SPEC-GOVERNANCE.md) — how the spec evolves.
3. [`rfcs/0001-agentop-memoryop.md`](./rfcs/0001-agentop-memoryop.md) — the foundational schema (once published).

## Relationship to OpenTelemetry

Replayd is a profile of OpenTelemetry's GenAI semantic conventions. Where the OTel `gen_ai.*` namespace defines an attribute that fits Replayd's needs, Replayd reuses it verbatim rather than inventing a parallel attribute. Divergences from OTel are documented inline in the RFC that introduces them, with rationale.

The reverse compatibility intent: any tool that consumes OpenTelemetry GenAI spans should be able to read a Replayd trace at the span level (losing only the replay-specific semantics that OTel doesn't model).
