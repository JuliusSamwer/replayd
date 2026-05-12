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

## Summary

This RFC defines the foundational data model of Replayd: the `AgentOp` event record, the `MemoryOp` subtype, the content-addressing scheme, the wire format (Arrow IPC streams and Parquet shards), the `env_cid` replay contract, the determinism tiers (`VERBATIM`, `ADVISORY`, `NONE`), and the `tool.purity` attribute. Together these form the minimum viable substrate for deterministic counterfactual replay over agent execution traces.

This RFC defines `MemoryOp` only as a concrete subtype. Other subtypes (`ToolOp`, `LLMOp`, `PlanOp`, `AgentSpawnOp`) are explicitly out of scope here; the schema is designed so they can land without breaking changes. See §13.

## Status of this document

Draft. Substantive review period: 30 days from the `updated:` date (this is a charter-adjacent change because it freezes the wire format for v0.1.0). Reviewer list and outreach plan tracked in [`docs/rfc-0001-review.md`](../../docs/rfc-0001-review.md) (forthcoming).

## Terminology

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** in this document are to be interpreted as described in [RFC 2119](https://datatracker.ietf.org/doc/html/rfc2119) and [RFC 8174](https://datatracker.ietf.org/doc/html/rfc8174) when, and only when, they appear in all capitals.

Additional Replayd-specific terms:

- **Agent** — A long-lived process or logical entity that takes actions, maintains memory, and invokes models or tools. Identified by an `agent_id` string that is stable across sessions.
- **Session** — A bounded period of agent activity, identified by `session_id`. A session corresponds to one "run" of an agent. Sessions MAY nest (sub-agents).
- **Trace** — The set of `AgentOp` records produced during one or more sessions, sharing a `trace_id`. The unit of replay.
- **Op** — Short for `AgentOp`. The atomic record of one operation. `MemoryOp` is the subtype defined in this RFC.
- **CAS** — Content-addressed storage. Blobs are keyed by the cryptographic hash of their canonical encoding.
- **Replay** — Re-execution of a trace, in one of three modes: verbatim, counterfactual, or ablation. See §9.

---

## 1. Motivation

### 1.1. The agent debugging problem

Existing tracing tools — LangSmith, Langfuse, Phoenix, Helicone, OpenTelemetry GenAI semconv — capture the surface events of an agent run: LLM calls with their prompts and responses, tool calls with their arguments and returns, latencies, costs. This is necessary but insufficient. For an agent of any nontrivial sophistication, the question "why did the agent do that?" almost never has an answer in the LLM call alone. The answer lies in **state that accumulates between calls**: episodic memory, summarization passes, retrieval results, reflection notes, scratchpad contents, retrieved facts from external stores.

Memory-layer projects (Letta / MemGPT, Mem0, Zep, LangMem, A-MEM, generative-agents-style reflection) each expose *what is stored* in their memory. None of them expose the **causal chain from memory state to subsequent agent behavior** in a form that supports perturbation. You cannot, today, take a captured agent run, change what was in memory at step 12, and observe what the agent would have done from step 13 onward.

That capability — counterfactual replay over memory state — is the wedge this RFC is designed to enable.

### 1.2. Why a new schema

OpenTelemetry's GenAI semantic conventions (`gen_ai.*`, stabilized through 2025) define attributes for LLM calls and tool calls. They do not define:

- A first-class concept of memory operations as a structured event type.
- Content-addressing of payloads such that a counterfactual edit is cheap and a replay engine can deduplicate.
- An explicit, machine-checkable contract for what makes a replay deterministic (`env_cid` in this RFC).
- Tool purity semantics that govern whether a tool call may be replayed live vs. served from cache.
- A DAG-shaped causal-dependency model (OTel spans are tree-shaped; agentic execution is not).

Replayd is therefore a **profile** of OTel: it reuses GenAI attributes verbatim where they fit, adds the missing concepts as a layered schema, and maps cleanly back to OTel spans for ecosystem compatibility (see §12). It is not a parallel tracing system.

### 1.3. Why `MemoryOp` first

The schema is general enough to host `ToolOp`, `LLMOp`, `PlanOp`, and `AgentSpawnOp` (§13). v0 captures `MemoryOp` only because:

1. Memory is the part of agent state for which no debugging tool exists.
2. Counterfactual replay over memory is structurally simpler than counterfactual replay over tool side effects (which requires §10's purity semantics, but the simplest interesting demo can be built on `MemoryOp` alone).
3. Shipping a narrow, complete capability is more credible than a broad, partial one.

---

## 2. Conceptual model

### 2.1. The unit of capture: AgentOp

The unit of capture in Replayd is the `AgentOp`. Every captured event MUST be expressible as an `AgentOp`. An `AgentOp` is:

- **Immutable.** Once written, an `AgentOp` MUST NOT be modified.
- **Content-addressed.** All non-scalar payloads (`inputs`, `outputs`, `env`) are referenced by their CAS digests, not inlined. See §6.
- **Causally linked.** Each op declares its causal dependencies on other ops (`parent_op_id`, `causal_deps`). This forms a DAG.
- **Typed by subtype.** The `type` field distinguishes subtypes (`MEMORY` in this RFC; others reserved).

### 2.2. The trace is a DAG

OpenTelemetry's span model is a tree: each span has at most one parent. Agentic execution does not respect this constraint. Common patterns that break it:

- Parallel tool calls whose results jointly feed a downstream decision (two parents).
- A memory retrieval that consults two independently-evolved stores (multiple causal dependencies).
- A sub-agent whose return value depends on multiple operations from the calling agent's trace.

Replayd models execution as a **directed acyclic graph** of ops. `parent_op_id` (optional, singular) preserves OTel compatibility for tree-shaped subgraphs; `causal_deps` (a list of op IDs) carries the additional edges. The replay engine SHALL use `causal_deps` ∪ `{parent_op_id}` as the dependency set when scheduling replay.

### 2.3. Content-addressing as a primitive

Counterfactual replay requires three things from the storage layer:

1. **Cheap diff.** Two traces that share most of their history should be storable in approximately the size of their differences. Content-addressing gives this for free.
2. **Cheap "did this change?" check.** When determining whether a downstream op is affected by a counterfactual edit, comparing CIDs is O(1).
3. **Cache reuse across replays.** An LLM call with identical model+prompt+sampler keyed by CID can be served from a previous replay's cache.

The cost is constant-factor: ~32 bytes of hash per blob reference, and a CAS write per blob. The benefit is that the entire replay engine's correctness rests on cheap, mechanical equality checks rather than structural comparison of complex payloads.

### 2.4. Sessions, traces, and agents

Three identifier scopes, in order of containment:

- `agent_id` — Stable across sessions. Identifies a logical agent (e.g., `"researcher-v3"`). Implementations SHOULD use a stable, human-meaningful string.
- `trace_id` — A 128-bit identifier, W3C Trace Context compatible. One trace contains one or more sessions. Sub-agents share the parent's `trace_id` (see §2.5).
- `session_id` — A 64-bit identifier scoped within a `trace_id`. Identifies one bounded "run." When sub-agents are spawned, the sub-agent gets its own `session_id` within the same trace.

### 2.5. Sub-agents

When agent A spawns agent B, the ops produced by B are part of the same `trace_id` as A's. B's ops carry a distinct `session_id`. The op in A that spawned B has its `op_id` referenced as the `parent_op_id` of the first op in B. The return-value op in A references B's terminal op via `causal_deps`. This preserves a clean DAG without requiring trace-boundary handling for sub-agent invocations.

---

## 3. AgentOp record (normative)

### 3.1. Schema (logical)

Every `AgentOp` MUST contain the following fields. Field semantics are defined in §3.2; wire encoding in §11; concrete Arrow schema in Appendix A.

| Field | Type | Required | Notes |
|---|---|---|---|
| `op_id` | uuidv7 (16 bytes) | yes | Identity. See §3.4. |
| `parent_op_id` | uuidv7 (16 bytes) | no | Optional singular parent (OTel-compat). |
| `causal_deps` | list<uuidv7> | yes (may be empty) | DAG edges in addition to `parent_op_id`. |
| `trace_id` | bytes (16) | yes | W3C Trace Context compatible. |
| `span_id` | bytes (8) | yes | W3C Trace Context compatible. |
| `agent_id` | string | yes | Logical agent identifier. |
| `session_id` | uint64 | yes | Session scope within trace. |
| `ts_unix_ns` | uint64 | yes | UTC nanoseconds since Unix epoch. |
| `seq` | uint64 | yes | Monotonic counter within `session_id` for tie-breaking. |
| `type` | enum<uint8> | yes | Subtype discriminant. See §3.6. |
| `inputs_cid` | digest (variable) | yes | CAS digest of the canonical-encoded inputs. |
| `outputs_cid` | digest (variable) | no | Present iff the op produced outputs. |
| `env_cid` | digest (variable) | yes | CAS digest of the replay environment. See §8. |
| `determinism` | enum<uint8> | yes | One of `VERBATIM`, `ADVISORY`, `NONE`. See §9. |
| `attributes` | map<string, value> | yes (may be empty) | OTel-compatible attribute bag. |
| `payload` | union<subtype> | yes | Subtype-specific fields. See §7 for `MemoryOp`. |

### 3.2. Field semantics

**`op_id`** — UUIDv7 ([RFC 9562](https://datatracker.ietf.org/doc/html/rfc9562)). UUIDv7 was chosen over ULID for ecosystem support; both are time-ordered. Implementations MUST generate `op_id` such that within a session, ops are byte-sortable in approximate causal order. (UUIDv7's 48-bit millisecond timestamp prefix achieves this.)

**`parent_op_id`** — The op_id of the direct parent, if there is exactly one. Provides OTel-style tree structure for tools that expect it. May be omitted (and is omitted, not zeroed, when absent — see Appendix A for null handling).

**`causal_deps`** — A list of op_ids on which this op causally depends, **in addition to** `parent_op_id`. The replay engine treats the union as the dependency set. Implementations MUST NOT include `parent_op_id` in `causal_deps` to avoid double-counting.

**`trace_id`, `span_id`** — Byte-identical to the W3C Trace Context spec ([w3.org/TR/trace-context](https://www.w3.org/TR/trace-context/)). Allows a Replayd trace to be consumed by any OTel-compliant span reader.

**`session_id`** — A 64-bit identifier scoped within `trace_id`. Implementations SHOULD generate `session_id` from a cryptographic RNG; collisions across traces are not catastrophic (the `(trace_id, session_id)` pair is the actual key) but should be rare.

**`ts_unix_ns`** — UTC nanoseconds since the Unix epoch. The spec deliberately does NOT mandate TAI (which would handle leap seconds correctly) because no major language runtime exposes TAI time without external libraries. The replay engine uses `(session_id, seq)` for ordering correctness; `ts_unix_ns` is for human inspection and cross-session approximation.

**`seq`** — A monotonic counter within `session_id`, starting at 0 and incrementing by 1 per op. Provides ordering correctness independent of wall-clock skew or leap-second weirdness. Multiple ops in a session MUST NOT share a `seq`.

**`type`** — A uint8 discriminant. Reserved values:

| Value | Subtype | Status |
|---|---|---|
| 0 | (reserved) | MUST NOT be used |
| 1 | `MEMORY` | Defined in this RFC |
| 2 | `TOOL` | Reserved for future RFC |
| 3 | `LLM` | Reserved for future RFC |
| 4 | `PLAN` | Reserved for future RFC |
| 5 | `AGENT_SPAWN` | Reserved for future RFC |
| 6–127 | (reserved for spec) | MUST NOT be used by implementations |
| 128–255 | (vendor extension range) | Implementations MAY use; MUST namespace via `attributes["replayd.vendor"]` |

**`inputs_cid`, `outputs_cid`, `env_cid`** — Content-addressed digests. See §6 for the format. `inputs_cid` is REQUIRED on every op; `outputs_cid` is OPTIONAL (an op need not produce outputs); `env_cid` is REQUIRED. An op without an `env_cid` cannot be replayed and MUST NOT be written by a conforming implementation.

**`determinism`** — One of `VERBATIM` (0), `ADVISORY` (1), `NONE` (2). See §9.

**`attributes`** — A flat map<string, value> where values are JSON-typed (string, int64, double, bool, null) or arrays thereof. Attribute keys SHOULD follow the OTel naming conventions (`gen_ai.*` for GenAI attributes; `replayd.*` for Replayd-specific; vendor prefixes for others). See §12.

**`payload`** — Subtype-specific. For `MEMORY` ops, the payload schema is defined in §7.

### 3.3. The DAG

The dependency set of an op is `causal_deps ∪ ({parent_op_id} if parent_op_id else ∅)`. Conforming implementations:

- MUST NOT produce cycles. The replay engine SHALL reject any trace containing a cycle.
- MUST ensure all dependency `op_id`s exist in the same `trace_id`. The replay engine SHALL reject traces with dangling dependencies, unless those dependencies are explicitly marked as `external` (see §3.5).
- SHOULD produce dependencies in causal order: an op's dependencies are written to the event log before the op itself. This is not required by the wire format but enables streaming consumption.

### 3.4. Identity rules

- `op_id` is globally unique. UUIDv7 collision probability is negligible.
- `(trace_id, session_id, seq)` is also globally unique and is the secondary key for ordered iteration.
- An implementation MUST NOT reuse an `op_id` across different content. If a retry produces a different output, it produces a different op (with a new `op_id`).

### 3.5. External dependencies

An op MAY declare a dependency on data not present in the trace (e.g., a tool result fetched from a live API at capture time, where the response is not re-fetchable). Such dependencies are recorded as a synthetic op with `type = TOOL` and `determinism = NONE`, whose `outputs_cid` references the captured response payload. The replay engine treats these as oracle inputs: it serves the captured payload during replay and refuses to live-execute the underlying call.

This mechanism is the foundation of §10's tool purity model; the full subtype is reserved for a later RFC.

### 3.6. Reserved `type` codes

See the table in §3.2. The reserved range (6–127) is deliberately wide to accommodate future subtypes without numeric collision with vendor extensions (128–255).

---

## 4. (intentionally reserved)

---

## 5. (intentionally reserved)

---

## 6. Content-addressing

### 6.1. Hash algorithm

The default hash algorithm is **BLAKE3** ([blake3-team/blake3](https://github.com/BLAKE3-team/BLAKE3), 32-byte output). BLAKE3 is chosen for:

- Throughput: ~5–10× faster than SHA-256 on commodity hardware; ~20× faster with SIMD.
- Security: cryptographic strength equivalent to SHA-256 against known attacks (preimage, collision, second-preimage).
- Simplicity: no length-extension vulnerability; no parameters to misconfigure.

A trace MAY declare a different hash algorithm in its trace header (§11.4) from the registered set:

| Code | Algorithm | Digest length | Status |
|---|---|---|---|
| 0x01 | BLAKE3-256 | 32 bytes | default |
| 0x02 | SHA-256 | 32 bytes | supported |
| 0x03–0xFF | (reserved) | — | future RFC |

All ops within a trace MUST use the same hash algorithm. Mixed-hash traces are not supported.

### 6.2. Canonical encoding

Before hashing, payloads MUST be encoded with **CBOR** ([RFC 8949](https://datatracker.ietf.org/doc/html/rfc8949)) in **Deterministic Encoding** (RFC 8949 §4.2.1), which guarantees:

- Map keys are sorted lexicographically by their encoded bytes.
- The shortest valid encoding is used for every value.
- No indefinite-length items.
- Floats are encoded in the smallest form that preserves the value.

Two semantically equal payloads MUST produce byte-identical CBOR, and therefore byte-identical CIDs. JSON is rejected as the canonical encoding because no JSON canonicalization spec has achieved consensus and round-tripping floating-point values is unreliable.

Tooling SHOULD provide JSON ↔ CBOR converters for human inspection; CBOR is the canonical form, JSON is presentation.

### 6.3. Digest format on the wire

A CID is a length-prefixed byte string:

```
cid := algorithm_code:uint8 || digest_length:uint8 || digest:bytes
```

For BLAKE3-256 and SHA-256, this yields a 34-byte CID. The redundancy of carrying the algorithm code per-CID (rather than only in the trace header) is intentional: it enables a trace to import CIDs from another trace via `causal_deps` (e.g., a cross-trace replay) without ambiguity.

### 6.4. CAS blob layout

Blobs are stored in a content-addressed object store. The reference filesystem layout is:

```
<root>/cas/<algo>/<aa>/<bb>/<full-cid-hex>
```

where `<aa>` and `<bb>` are the first two and next two hex characters of the digest. This bounds directory fan-out to 256, avoiding filesystem performance cliffs.

Object-store backends (S3, GCS, Azure Blob) use the same logical prefix structure. Compression of blobs is implementation-defined (zstd-3 RECOMMENDED for blobs ≥1 KiB; blobs <1 KiB SHOULD NOT be compressed).

### 6.5. Round-trip requirement

An implementation is capture-conformant only if, for every op it writes:

```
cid_compute(canonical_cbor_encode(payload)) == op.inputs_cid
```

and analogously for `outputs_cid` and `env_cid`. The conformance suite (§14 / `spec/conformance/`) exercises this property.

---

## 7. MemoryOp subtype (normative)

A `MemoryOp` is an `AgentOp` with `type = MEMORY` (1). Its payload conforms to the schema below.

### 7.1. Kinds

The `kind` field discriminates the operation performed:

| Kind | Code | Meaning |
|---|---|---|
| `READ` | 1 | Fetch a value by exact key. |
| `WRITE` | 2 | Insert a new value at a key (or under a generated key for content-addressed stores). |
| `UPDATE` | 3 | Replace an existing value at a key. |
| `DELETE` | 4 | Remove a key. |
| `REFLECT` | 5 | A reflection / consolidation operation that derives new memory from existing memory. |
| `FORGET` | 6 | Decay or eviction; semantically distinct from DELETE in that it is policy-driven, not user-initiated. |
| `RETRIEVE` | 7 | Similarity / semantic / hybrid retrieval. Returns a ranked set of results. |
| `LINK` | 8 | Establish a typed relationship between two memory items (for graph-shaped memory stores; A-MEM-style). |

Implementations MUST NOT introduce additional kinds without an RFC amending this table.

### 7.2. Payload schema

The `payload` of a `MemoryOp` is a CBOR map with the fields below. All field names are canonical (CBOR keys are strings encoded per §6.2).

| Field | Type | Required for kinds | Notes |
|---|---|---|---|
| `kind` | uint8 | all | One of the codes in §7.1. |
| `store` | string | all | Logical store name (e.g., `"episodic"`, `"working"`, `"semantic"`). |
| `keys` | list<string> | all | The keys touched. For `RETRIEVE`, this is the set of result keys. |
| `value_cid` | cid | WRITE, UPDATE, REFLECT | The CAS digest of the written/produced value. |
| `prior_value_cid` | cid | UPDATE, DELETE | The CAS digest of the value being replaced or deleted; enables cheap diffing. |
| `query_cid` | cid | RETRIEVE | The CAS digest of the query (text, embedding, hybrid). |
| `query_kind` | enum<uint8> | RETRIEVE | `1` = text, `2` = embedding, `3` = hybrid. |
| `hit_cids` | list<cid> | RETRIEVE | CAS digests of the returned results, in returned order. |
| `scores` | list<float64> | RETRIEVE | Retrieval scores, parallel to `hit_cids`. |
| `top_k_requested` | uint32 | RETRIEVE | The `k` parameter passed to the retriever. |
| `policy_id` | string | REFLECT, FORGET | An identifier for the policy that drove the operation (e.g., `"summarize@v2"`, `"recency_decay@v1"`). |
| `from_keys` | list<string> | LINK | The source keys of the link. |
| `to_keys` | list<string> | LINK | The target keys of the link. |
| `link_type` | string | LINK | The link type (e.g., `"causes"`, `"follows"`, `"contradicts"`). |
| `link_metadata_cid` | cid | LINK (optional) | Additional structured metadata about the link. |

Fields not listed for a kind MUST NOT be present in payloads of that kind. The conformance suite validates this.

### 7.3. Retrieval semantics

`RETRIEVE` is the most operationally complex kind because counterfactual replay edits often target it. The schema decisions:

- **`hit_cids` is in the schema, not the attribute bag.** Counterfactual replay needs to edit the result set; first-class status is justified.
- **`scores` is parallel to `hit_cids`.** A counterfactual edit may also change scores (e.g., to simulate a different retriever). The lists MUST be the same length.
- **`query_cid` references a CAS blob containing the query.** For text queries, the blob is the raw text bytes encoded canonically. For embedding queries, the blob is the embedding vector encoded canonically (a CBOR-encoded array of float64). For hybrid queries, the blob is a CBOR map of `{"text": ..., "embedding": [...]}`.

The schema does NOT specify which embedding model was used, which retrieval index was queried, or how the retriever combined scores. Those details belong in `attributes` (using the `replayd.retriever.*` namespace) or in `env_cid` (if they affect replay determinism).

### 7.4. Stores and namespacing

`store` is a free-form string. The Replayd project maintains a list of conventional names (`episodic`, `working`, `semantic`, `procedural`, `scratch`) in [`docs/store-conventions.md`](../../docs/store-conventions.md) (forthcoming). Implementations MAY use any name; convention names SHOULD be reserved for their conventional meaning.

### 7.5. Reflection and consolidation

`REFLECT` is the kind for any operation that produces memory from memory: summarization, consolidation, fact extraction, MemGPT-style core-memory updates, generative-agents reflection passes. The `value_cid` is the produced memory; the `causal_deps` of the op MUST include all input memory ops that the reflection consumed; the `policy_id` names the algorithm. This is sufficient to make reflection counterfactually replayable: editing one of the inputs invalidates the reflection's output and forces live re-execution.

### 7.6. What `MemoryOp` does NOT model

By design, this RFC does not constrain:

- Memory store implementation (vector DB, graph DB, KV store, file system).
- Consolidation policies (the algorithm behind `REFLECT`).
- Eviction strategies (the algorithm behind `FORGET`).
- Memory access control or multi-tenancy.

These are implementation concerns. The schema's job is to capture *what happened* in a form that supports replay; it does not prescribe *how the memory layer works*.

---

## 8. `env_cid`: the replay contract

Every op carries an `env_cid`. The CAS blob it references is a CBOR map describing the environment in which the op executed. Replay determinism is meaningful **only relative to the captured environment**; an op cannot be replayed against a different `env_cid` without explicit acknowledgment from the user.

### 8.1. Required fields

The environment record is a CBOR map with the following fields. All are REQUIRED:

| Field | Type | Notes |
|---|---|---|
| `model` | object | LLM identity (§8.2). Empty `{}` if no model was invoked. |
| `tools` | list<object> | Tool catalog (§8.3). Empty `[]` if no tools were available. |
| `system_prompt_cid` | cid \| null | CAS digest of the system prompt, if any. |
| `sampler` | object | Sampler configuration (§8.5). Empty `{}` if not applicable. |
| `rng_seed` | int64 \| null | RNG seed if deterministic sampling is in effect; otherwise null. |
| `replayd_version` | string | Replayd spec version this env was captured under (e.g., `"0.1.0"`). |

### 8.2. Model identity

```cbor
{
  "provider": "anthropic" | "openai" | "google" | "vllm" | <vendor>,
  "model_id":     string,    # e.g., "claude-opus-4-7"
  "model_version": string,   # e.g., "20260101", or a content-hash for local models
  "context_window": uint32,
  "supports_seeded_sampling": bool
}
```

`supports_seeded_sampling` is the field that gates the determinism tier (§9): when `false`, no op against this model can be `VERBATIM`.

### 8.3. Tool catalog

A list of tool descriptors:

```cbor
[
  {
    "name":       string,
    "schema_cid": cid,        # CAS digest of the canonical tool schema (JSON Schema, CBOR-encoded)
    "purity":     "pure" | "idempotent" | "impure"   # see §10
  },
  ...
]
```

The tool catalog represents the set of tools **available** during execution, not necessarily called. Differences in available tools change the model's prompt (because the tool schemas are typically injected into the system prompt), so the catalog must be part of `env_cid`.

### 8.4. System prompt

A single CAS digest of the system prompt's canonical text. Null if no system prompt was used.

### 8.5. Sampler configuration

```cbor
{
  "temperature":      float64,
  "top_p":            float64,
  "top_k":            uint32 | null,
  "max_tokens":       uint32 | null,
  "stop_sequences":   list<string>,
  "additional":       map<string, value>    # vendor-specific knobs
}
```

### 8.6. RNG seed

A signed 64-bit integer, or null. Determinism tier `VERBATIM` requires `rng_seed != null` AND `model.supports_seeded_sampling == true`.

### 8.7. Why content-address the environment

The env record is content-addressed for the same reasons as payloads: cheap diff (did the env change?), cheap dedup (most ops in a session share an env), and clean reasoning about replay validity (an op is replayable against env `X` iff its `env_cid == X`).

---

## 9. Determinism tiers

Every op carries a `determinism` enum. The tier governs the replay engine's behavior and the assertions it makes.

### 9.1. VERBATIM (code: 0)

The op is byte-equality replayable. The replay engine MUST, when replaying a `VERBATIM` op:

- Re-execute the op against the recorded inputs and the captured environment.
- Compare the produced outputs (CAS-encoded) to the recorded `outputs_cid`.
- Fail loudly on mismatch.

An op MAY be `VERBATIM` only if:

- The op consumes no live side-effecting resources (network, clock, randomness) other than through fields captured in `env_cid`.
- For LLM ops: the model supports seeded sampling and the seed is in `env_cid`.
- For tool ops: the tool is declared `pure` or `idempotent` (§10).
- For memory ops: always permissible (memory ops are deterministic given their inputs).

`VERBATIM` ops form the CI gate. The conformance suite asserts byte-equality on them. Implementations that cannot meet this bar for an op MUST mark it `ADVISORY` instead.

### 9.2. ADVISORY (code: 1)

The op is replayable, but the replay engine does not assert byte-equality. The engine SHALL:

- Re-execute the op against the recorded inputs and captured environment.
- Surface a diff between the recorded outputs and the live outputs, labeled `advisory`.
- Pass the diff to downstream ops as the live result (i.e., counterfactual replay continues; it does not halt on advisory divergence).

`ADVISORY` is the honest tier for:

- LLM calls against providers that do not expose seeded sampling (Anthropic's API as of the time of this RFC).
- Idempotent tools whose outputs may vary in non-meaningful ways (e.g., timestamps in metadata).
- Any op for which determinism is desirable but not achievable.

Semantic-equivalence scoring (cosine similarity, edit distance, LLM-judge) over advisory diffs is **explicitly out of scope** for this RFC. It is a research problem and will be addressed in RFC-0007 (planned). For v0.1.0, advisory diffs are presented to the user without any equivalence claim.

### 9.3. NONE (code: 2)

The op cannot be replayed. The replay engine SHALL:

- Refuse to live-execute the op.
- Serve the recorded `outputs_cid` as an oracle result to downstream ops.
- Surface a notice that this op was treated as an oracle.

`NONE` is the correct tier for:

- Network fetches whose responses depend on time (e.g., "today's news").
- Tool calls with non-idempotent side effects (sending an email, writing to a database, charging a credit card).
- LLM calls where neither the provider nor the configuration permits deterministic re-execution AND the user has opted out of advisory live re-execution.

### 9.4. Tier selection guidance (non-normative)

For implementations choosing the tier of a captured op:

- If you can byte-equality replay, pick `VERBATIM`.
- If you can re-execute but not assert equality, pick `ADVISORY`.
- If you cannot re-execute or the side effects make re-execution unsafe, pick `NONE`.

When in doubt, prefer the more conservative (higher-numbered) tier. A `NONE` op is always replay-safe (it is oracle-served); a `VERBATIM` op that turns out to be non-deterministic is a correctness bug.

### 9.5. CI implications

The Replayd conformance suite asserts:

- 100% byte-equality replay on all `VERBATIM` ops in the test fixtures.
- Successful execution (no engine crashes) on `ADVISORY` and `NONE` ops; their outputs are not compared.
- Schema validity on all ops regardless of tier.

A reference implementation that fails any `VERBATIM` byte-equality assertion is non-conformant.

---

## 10. Tool purity

Tool calls vary widely in how they may safely be replayed. The spec encodes this as a `purity` field on each entry in the tool catalog (§8.3).

### 10.1. Tiers

| Tier | Replay behavior |
|---|---|
| `pure` | The tool's output is a deterministic function of its inputs and the captured environment. Replay re-executes the tool live; byte-equality MAY be asserted. |
| `idempotent` | The tool may be re-executed any number of times without externally-observable side effects beyond the first call, but its output may vary slightly (e.g., timestamp metadata). Replay re-executes live; byte-equality is NOT asserted (tier downgrades to `ADVISORY`). |
| `impure` | The tool has non-replayable side effects (sends mail, writes to DB, etc.). Replay serves the recorded output as an oracle; live execution is refused (tier downgrades to `NONE`). |

### 10.2. Declaration

Tool purity is declared by the integration adapter at the time of tool registration. Adapters SHOULD provide reasonable defaults for well-known tools and MUST allow users to override.

A tool whose purity is not declared MUST be treated as `impure`. The replay engine will refuse to live-execute it and serve the recorded output as an oracle. This is a safety default: a developer who does not know whether a tool has side effects gets the safe behavior automatically.

### 10.3. Interaction with the determinism tier

The tool's purity bounds the maximum determinism tier of any op that calls it:

| Tool purity | Maximum op determinism |
|---|---|
| `pure` | `VERBATIM` |
| `idempotent` | `ADVISORY` |
| `impure` | `NONE` |

An op's actual tier MAY be lower than its tool-purity-implied maximum (e.g., a `pure` tool called against a model without seeded sampling still yields a `ADVISORY` op because the model's sampling, not the tool, is the non-determinism source).

---

## 11. Wire format

### 11.1. Layered format

Replayd defines two layered wire formats:

- **Arrow IPC stream** (canonical, in-flight). Used for streaming exporters, CLI piping, and the in-memory record representation. Schema is fixed; see Appendix A.
- **Parquet shards** (storage, at-rest). Used for durable storage and analytical query. Schema matches the Arrow schema 1:1.

Implementations MUST be able to read both. Implementations SHOULD write Parquet for durable storage and use Arrow IPC for short-lived streams.

### 11.2. Why Arrow + Parquet

- Both are open, widely-supported columnar formats.
- DuckDB, Polars, Spark, Pandas, and every modern data tool reads them natively. The viewer (Next.js + DuckDB-WASM) loads Parquet directly.
- The columnar layout makes scans by `agent_id`, `session_id`, or `type` cheap.
- Zstd compression (level 3 recommended) on the Parquet writer gives ~10× compression ratios on typical agent traces with minimal CPU cost.

Rejected alternatives: JSON-lines (no schema, no compression, no analytical query), Protobuf-bundled-as-files (no analytical query, requires schema distribution), custom format (rejected on first principles).

### 11.3. Parquet shard layout

A trace is a directory tree:

```
<root>/
  trace.json                # trace header (§11.4)
  ops/
    agent_id=<agent>/date=YYYY-MM-DD/<session-id>-<seq-range>.parquet
  cas/
    <see §6.4>
```

The partition columns (`agent_id`, `date`) match Hive-style partitioning, so any partition-aware reader (DuckDB, Spark, Athena, etc.) can prune scans without engine-specific configuration.

Within a shard, rows are sorted by `(session_id, seq)`. Within a `(trace_id, session_id)`, `seq` is dense (no gaps).

### 11.4. Trace header

`trace.json` is a small JSON document (not CBOR — humans read this file):

```json
{
  "replayd_spec_version": "0.1.0",
  "trace_id":            "<hex>",
  "hash_algorithm":      "BLAKE3-256",
  "created_at":          "2026-05-11T14:32:00Z",
  "writer":              { "name": "replayd-python", "version": "0.1.0" },
  "agents":              [ { "agent_id": "researcher-v3", "first_seen_at": "2026-05-11T14:32:01Z" } ],
  "session_count":       1,
  "op_count":            12483,
  "sealed":              true
}
```

The header is the entry point for any consumer of the trace. `sealed: true` indicates no more ops will be written; `false` indicates the trace is still active.

---

## 12. OpenTelemetry alignment

Replayd is a profile of OTel GenAI semconv. The mapping below is normative.

### 12.1. Field mapping

| Replayd field | OTel attribute / field | Notes |
|---|---|---|
| `trace_id` | OTel `trace_id` | Byte-identical. |
| `span_id` | OTel `span_id` | Byte-identical. |
| `parent_op_id` | OTel `parent_span_id` | Replayd uses op_id; an OTel exporter maps op_id → span_id. |
| `agent_id` | `gen_ai.agent.id` | Replayd makes it required; OTel makes it optional. |
| `session_id` | `gen_ai.conversation.id` | Replayd uses 64-bit int; OTel uses string. Conversion is decimal stringification. |
| `ts_unix_ns` | OTel start time | Identical semantics. |
| `attributes` | OTel span attributes | Replayd attributes ARE OTel attributes. |
| `MemoryOp` payload | OTel events + attributes | An OTel exporter renders each `MemoryOp` as a span with `gen_ai.operation.name = "memory_op"` and the payload fields as `gen_ai.memory.*` attributes. |

A future RFC will propose `gen_ai.memory.*` attributes upstream to the OTel GenAI semconv working group.

### 12.2. Deliberate divergences

- **DAG vs. tree.** OTel spans form a tree. Replayd's `causal_deps` is not representable as OTel parent links. When exporting to OTel, additional `causal_deps` are encoded as `replayd.causal_deps` (a list of span_id hex strings) in the span's attributes. Consumers that don't understand them lose the DAG edges; consumers that do can reconstruct.
- **Content-addressing.** OTel has no native CAS concept. Replayd CIDs are encoded as hex strings in OTel attributes (`replayd.inputs_cid`, etc.). The CAS blobs travel out-of-band.

### 12.3. Replayd-as-exporter

A reference OTel exporter is provided in the Python SDK. Setting it up:

```python
from opentelemetry import trace as otel_trace
from replayd.otel import ReplaydSpanExporter
from opentelemetry.sdk.trace.export import BatchSpanProcessor

provider = otel_trace.get_tracer_provider()
provider.add_span_processor(BatchSpanProcessor(ReplaydSpanExporter(root="./traces")))
```

This is the recommended integration path for users already on OTel. The exporter consumes OTel spans, augments them with Replayd-required fields (computing CIDs, determinism tier, env_cid where derivable), and writes the Parquet shards.

---

## 13. Extension points

This RFC is designed to be extended without breaking changes. The extension paths:

### 13.1. New AgentOp subtypes

To add a subtype (e.g., `ToolOp` in a future RFC):

1. Allocate a `type` code from the reserved range (2–127).
2. Define the subtype's payload schema as a CBOR map, following the same conventions as `MemoryOp`.
3. Declare the determinism tier and tool-purity interaction.
4. Submit as a new RFC. Backward compatibility: existing implementations ignore unknown subtypes by default (with a warning).

### 13.2. New attributes

Attributes (§3.2) are an open namespace. The conventions:

- `gen_ai.*` — owned by OTel; Replayd does not introduce new keys here.
- `replayd.*` — owned by this spec.
- `<vendor>.*` — implementation-specific.

Adding a new `replayd.*` attribute requires a brief RFC (a one-page Type-1 RFC suffices). Adding a `<vendor>.*` attribute requires no spec action.

### 13.3. Versioning

The spec uses semver (see SPEC-GOVERNANCE.md). MINOR releases MAY add subtypes, kinds, and attributes. MINOR releases MUST NOT change existing field semantics. MAJOR releases are reserved for breaking changes and require migration tooling.

---

## 14. Non-goals

The following are explicitly out of scope for this RFC. Each is tracked for a future RFC where indicated.

- **Streaming wire protocol** (HTTP/gRPC) — RFC-0003 planned.
- **Multi-tenant authentication / authorization** on traces — RFC-0004 planned.
- **A query language over traces** — out of scope for v0; users query traces with DuckDB SQL directly.
- **Semantic-equivalence scoring for advisory replay** — RFC-0007 planned.
- **Subtypes other than `MemoryOp`** — `ToolOp`, `LLMOp`, `PlanOp`, `AgentSpawnOp` each get their own RFC.
- **Memory store implementation** — Replayd is not a memory backend. It captures what a memory backend did; it does not implement one.

---

## 15. Open questions

The questions below are tracked and MUST be resolved before this RFC moves from `draft` to `accepted`.

1. **UUIDv7 vs. ULID** — current draft picks UUIDv7. Reviewers from the standards-leaning camp may push for ULID's lexicographic sortability as a string. Final decision pending review.
2. **Whether `seq` is strictly per-session or per-trace.** Current draft: per-session. Per-trace is simpler but creates a write-coordination hotspot for distributed agents.
3. **Whether `outputs_cid` should ever be omitted on success.** Current draft: it may be omitted (some ops legitimately produce no outputs, e.g., a `MemoryOp.DELETE`). An alternative is to require a sentinel "empty" CID. Argument against the sentinel: it wastes 34 bytes per such op for no semantic benefit.
4. **Embedding vector encoding.** Current draft: CBOR-encoded array of float64. This is wasteful for high-dimensional embeddings. Alternative: a typed Arrow tensor encoding via a Replayd-defined CBOR tag. Decision deferred to a follow-up; v0 accepts the inefficiency.
5. **Default behavior when a tool's purity is undeclared.** Current draft: treat as `impure` (safe default). Some reviewers may argue this is too conservative and breaks naïve adapter integrations; the counterargument is that a noisy default is preferable to a silently-wrong one.

---

## 16. Future work

Adjacent design areas this RFC enables but does not specify:

- **Trace federation** — multiple trace files merged into a logical "view" for cross-session analysis. CAS-level dedup makes this efficient.
- **Privacy-preserving replay** — redaction of CAS blobs (e.g., PII in retrieved documents) while preserving the schema and the DAG. The `outputs_cid` of a redacted op is the redacted blob; the trace remains internally consistent but the original content is irrecoverable.
- **Differential traces** — store only the delta between two related runs. Content-addressing makes this nearly free.
- **Trained replay** — using a trace as training data for an agent's own self-correction. Out of scope for the spec but enabled by it.

---

## 17. Acknowledgments

This RFC draws on prior art in distributed tracing (OpenTelemetry, OpenTracing, W3C Trace Context), data lineage (OpenLineage, MLflow), content-addressed systems (Git, IPFS, Nix), and agent memory research (MemGPT, A-MEM, MemoryBank, generative-agents). Specific debts:

- OpenTelemetry GenAI semconv working group — for the `gen_ai.*` namespace and the discipline of profile-not-fork.
- The BLAKE3 team — for a hash function that is fast enough to use universally.
- The Apache Arrow / Parquet maintainers — for a columnar format that made the "no servers in v0" plan viable.
- The CBOR working group — for deterministic encoding semantics that JSON lacks.

Once a private review round completes (week 2), reviewer names will be added with consent.

---

## Appendices

### Appendix A: Arrow schemas

*(To be added before this RFC moves from `draft` to `accepted`. Will include the full Arrow `Schema` for `AgentOp`, `MemoryOp` payload encoding within Arrow, and the union-type encoding for the `payload` field.)*

### Appendix B: JSON-Schema mirror

*(To be added. Non-normative; provided for tooling convenience.)*

### Appendix C: Example traces

*(To be added: three small end-to-end traces — a Letta session, a Mem0 session, and a synthetic trace covering all `MemoryOp` kinds.)*

---

## References

- RFC 2119, RFC 8174 — IETF keyword conventions.
- RFC 9562 — UUID specification (UUIDv7).
- RFC 8949 — CBOR.
- W3C Trace Context — https://www.w3.org/TR/trace-context/
- OpenTelemetry GenAI semantic conventions — https://opentelemetry.io/docs/specs/semconv/gen-ai/
- BLAKE3 — https://github.com/BLAKE3-team/BLAKE3
- Apache Arrow — https://arrow.apache.org/
- Apache Parquet — https://parquet.apache.org/
- MemGPT / Letta — https://github.com/letta-ai/letta
- A-MEM — https://arxiv.org/abs/2502.12110 *(citation pending verification)*
- Mem0 — https://github.com/mem0ai/mem0
- Zep — https://github.com/getzep/zep
