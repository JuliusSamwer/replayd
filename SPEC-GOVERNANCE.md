# Replayd Spec Governance

This document defines how the Replayd specification evolves. The spec is the load-bearing artifact of the project (see [`CHARTER.md`](./CHARTER.md) invariant I-1) and is governed more carefully than the reference implementation.

## Roles

- **Author** — a contributor who writes and proposes an RFC. Anyone may be an author.
- **Shepherd** — a maintainer who guides an RFC through the process. Assigned by the TSC when an RFC is opened.
- **Technical Steering Committee (TSC)** — the body that makes final decisions on RFC acceptance, charter amendments, and project direction. TSC membership is documented in `MAINTAINERS.md` (forthcoming once membership stabilizes).

For v0, the TSC consists of the founding maintainer(s). The TSC will expand to include external contributors as the project matures, with the explicit goal of reaching ≥3 organizationally-independent members before any foundation submission.

## RFC process

Modeled on the IETF "rough consensus and running code" tradition and the OpenTelemetry OTEP process.

### 1. Pre-RFC discussion (optional)

For large or potentially controversial changes, open a GitHub Discussion or Issue first to gauge interest. Skip this for tightly-scoped technical changes.

### 2. Draft

Copy `spec/rfcs/0000-template.md` to `spec/rfcs/NNNN-short-name.md` where `NNNN` is the next available number (zero-padded to four digits). Fill in the template fields. Open a PR.

### 3. Review

- The PR description summarizes the RFC and identifies the shepherd.
- Substantive discussion happens as inline PR comments on the RFC document and as PR-level threads.
- Public comment period: **minimum 14 days** for non-breaking changes, **minimum 30 days** for breaking changes or charter-adjacent changes.
- The shepherd is responsible for synthesizing feedback, ensuring all substantive objections are addressed (resolved, deferred with rationale, or explicitly overruled), and surfacing the RFC to the TSC.

### 4. Decision

- **Accepted** — merged with `status: accepted`. Implementation may proceed; the RFC is part of the next spec version.
- **Postponed** — left open with `status: postponed`. Discussion continues; no merge.
- **Rejected** — closed with `status: rejected` and rationale recorded in the closing comment.

TSC decisions are taken by rough consensus. If consensus is not achievable, a simple majority of TSC members suffices for non-charter changes. Charter changes require supermajority (≥2/3).

### 5. Implementation

Implementations are not required to land in the same PR as the RFC. An RFC's `status` field tracks lifecycle:

- `draft` — proposed, under review.
- `accepted` — spec change approved; implementation in progress.
- `implemented` — at least one conforming implementation exists.
- `stable` — implemented across multiple SDKs, fixture-verified, considered frozen.
- `superseded` — replaced by a later RFC; see the `supersedes` field.
- `withdrawn` — author or TSC withdrew before acceptance.

## Versioning

The spec uses semantic versioning at the document level. `MAJOR.MINOR.PATCH`:

- **MAJOR** — breaking changes to the wire format or semantics. Requires migration guidance.
- **MINOR** — additive changes (new fields, new AgentOp subtypes, new attribute namespaces). Backward-compatible.
- **PATCH** — clarifications, typo fixes, non-normative changes.

The current spec version is recorded in `spec/VERSION`.

## Conformance

A conformance test suite lives in `spec/conformance/`. Any implementation claiming conformance to a given spec version must pass the corresponding test vectors. The conformance suite is the operational definition of "is this implementation a Replayd implementation?"

## Amendments to this document

Changes to `SPEC-GOVERNANCE.md` follow the RFC process and require TSC supermajority. Changes that would weaken the public comment period, remove the DCO requirement, or grant any entity privileged status are prohibited by charter invariants I-2 and I-3 and require charter amendment first.
