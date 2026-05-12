# Conformance Test Suite

This directory contains the test vectors and conformance criteria for Replayd implementations. The conformance suite is the operational definition of "is this implementation a Replayd implementation?" — passing the suite for a given spec version is the criterion for claiming conformance.

## Status

Pre-v0. Test vectors will land alongside RFC-0001 acceptance.

## Structure (planned)

```
conformance/
  vectors/                Test inputs and expected outputs.
    capture/              Capture-side: given an event stream, produce these CAS blobs and Parquet rows.
    replay-verbatim/      Replay-side: given this trace, verbatim replay must produce these assertions.
    replay-counterfactual/Replay-side: given this trace and this edit, produce this divergent trace.
    schema/               Schema validation: these payloads MUST/MUST NOT validate.
  runners/                Reference test harnesses per language (Python, TS).
  CONFORMANCE.md          The conformance criteria document.
```

## Conformance levels (proposed)

- **Capture-conformant** — the implementation can produce traces that replay clean under the reference engine.
- **Replay-conformant** — the implementation can consume conformant traces and execute verbatim, counterfactual, and ablation replay correctly.
- **Full-conformant** — both of the above.

An implementation declares its conformance level in its README. The Replayd project maintains a registry of declared-conformant implementations (forthcoming).
