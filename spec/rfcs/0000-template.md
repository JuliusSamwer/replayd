---
rfc: 0000
title: <one-line title>
status: draft
authors:
  - <name> <<email>>
shepherd: <maintainer-handle or TBD>
created: YYYY-MM-DD
updated: YYYY-MM-DD
supersedes: []
superseded_by: null
spec_version_target: 0.1.0
---

# RFC-0000: <title>

## Summary

One paragraph. What does this RFC propose and why does it matter?

## Motivation

What problem is being solved? Cite concrete examples — agent frameworks, real bugs, gaps in existing tooling. What's the cost of not adopting this?

## Guide-level explanation

Explain the proposal as if teaching it to a developer who has read the README and the current spec. Use examples. This section is the part most readers will skim — make it precise.

## Reference-level explanation

The normative specification. Schema definitions, wire formats, attribute names, semantics. This is what an implementer codes against. Use [RFC 2119](https://datatracker.ietf.org/doc/html/rfc2119) keywords (MUST, SHOULD, MAY) precisely.

## Determinism implications

For RFCs that touch the replay engine or capture semantics: which determinism tier(s) are affected? Does this proposal preserve byte-equality replay where it currently holds? If it relaxes determinism, justify the trade.

## Compatibility

- Is this a breaking change to the wire format?
- Existing traces — do they remain readable?
- Existing implementations — what migration is required?

## Alternatives considered

What other designs were considered and rejected? Why? Include alternatives the reader is likely to propose ("why not just X?").

## Prior art

OpenTelemetry, OpenLineage, MLflow, IETF specs, academic work. Cite specifically. If this RFC borrows a pattern, name the source.

## Unresolved questions

Open issues this RFC defers. The RFC may be accepted with unresolved questions if they are tractable to handle in follow-up RFCs.

## Future work

Adjacent changes this RFC enables but does not specify. Not a commitment to deliver — a sketch of the landscape.
