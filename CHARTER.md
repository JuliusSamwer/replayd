# Replayd Charter

This document defines the invariants of the Replayd project. These commitments hold at every version. Changing them requires an explicit governance amendment (see [`SPEC-GOVERNANCE.md`](./SPEC-GOVERNANCE.md) §Amendments) and supermajority approval from the Technical Steering Committee.

## Mission

To become the canonical open standard for agent execution traces — the way OpenTelemetry became canonical for distributed tracing — beginning with the narrow wedge of agent memory interpretability and counterfactual replay.

## Invariants

### I-1. Spec lives separate from implementation.

The `/spec` directory contains RFC-style markdown documents. It contains no code. The spec versions independently of any reference implementation. Any conforming implementation is welcome; the reference implementation has no privileged status in the spec.

### I-2. Apache 2.0, DCO sign-off, no CLA.

All code and spec contributions are licensed under Apache License 2.0. All contributions require a [Developer Certificate of Origin](https://developercertificate.org/) sign-off in the commit trailer (`Signed-off-by:`). No Contributor License Agreement is required, and none will be introduced. This invariant exists specifically to prevent any single entity from acquiring rights to relicense the project.

### I-3. Reference implementation is production-grade.

The reference SDK and replay engine are not crippled, watermarked, throttled, or otherwise degraded to drive adoption of any commercial product. If a feature would meaningfully improve the reference implementation for production users, it belongs in the reference implementation.

### I-4. The project name and trademark are vendor-neutral.

Replayd is not named after any company, and its trademark (when registered) will be held by a vendor-neutral entity — a foundation (LF, CNCF, or equivalent) or a purpose-built nonprofit. No single commercial entity may control the trademark.

### I-5. Spec and product live in different GitHub organizations.

If any commercial entity builds a product on top of Replayd, that product lives in a separate GitHub organization from the spec and reference implementation. The boundary is structural, not aspirational.

### I-6. The schema is designed to extend.

`MemoryOp` is one subtype of `AgentOp` from commit one. The spec accommodates additional `AgentOp` subtypes (tool calls, planning steps, sub-agent invocations, model calls) without breaking changes to existing subtypes. v0's narrow scope is a release strategy, not a schema constraint.

### I-7. OpenTelemetry-foundation.

Replayd is a profile of OpenTelemetry's GenAI semantic conventions, not a parallel tracing system. Replayd's wire-level semantic conventions are aligned with `gen_ai.*` namespace conventions wherever possible. Divergences are documented with rationale in the spec.

### I-8. Determinism claims are tiered and honest.

The spec defines explicit replay-determinism tiers (`VERBATIM`, `ADVISORY`, `NONE`). The reference implementation labels every captured operation with its tier. Verbatim-tier operations are byte-equality assertable. Advisory-tier operations surface diffs without making correctness claims. The project will not claim deterministic replay for providers or configurations where it is not actually achievable.

## Governance posture

Replayd's governance is designed to be foundation-track from inception. The Technical Steering Committee structure, RFC process, and license choices are CNCF-Sandbox-compatible. The project does not commit to applying to any specific foundation, but commits to not adopting structures that would foreclose that option.

## Amendments

Amendments to this charter require:

1. An RFC describing the proposed change and its rationale.
2. A minimum 30-day public comment period.
3. Supermajority approval (≥2/3) of the Technical Steering Committee.

Amendments may not weaken invariants I-1 through I-5. Removing any of those invariants requires forking the project under a different name.
