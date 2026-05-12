"""Counterfactual + ablation replay — the wedge.

Given a captured trace, edit one MemoryOp (change its value, swap retrieval
results, or remove it entirely) and produce a divergent trace where:

  - The edited op carries new content-addressed identity (new value_cid /
    outputs_cid / inputs_cid).
  - Downstream ops are partitioned into:
      * UNAFFECTED: their inputs do not depend on the edit; they replay
        verbatim from cache.
      * AFFECTED:   they transitively depend on the edited op via
        causal_deps. For deterministic MemoryOps (WRITE/UPDATE/DELETE/
        READ/FORGET/LINK), the captured content is a frozen
        record-of-fact and doesn't auto-mutate. For REFLECT and
        RETRIEVE, the captured content WOULD have changed under a
        real agent run; the engine flags them as `requires_reexecution`
        and surfaces this in the diff. Actually re-executing them
        requires the LLMOp / live-retriever machinery that arrives in
        later RFCs.

This is the honest v0 boundary: the engine performs the *structural*
counterfactual (new CAS identity for the edited op, propagated
downstream-impact set) and surfaces what would need live re-execution.
The launch demo is built on this surface.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from replayd._cbor import encode_canonical
from replayd.cas import CasStore
from replayd.cid import Cid, compute_cid_from_bytes

from .dag import Dag
from .loader import LoadedOp

__all__ = [
    "AblationEdit",
    "AffectedReason",
    "CounterfactualResult",
    "Edit",
    "RetrieveHitsEdit",
    "ScoresEdit",
    "ValueEdit",
    "apply_edit",
]

# Mirrors replayd.ops.MemoryOpKind.
_K_WRITE = 2
_K_UPDATE = 3
_K_REFLECT = 5
_K_RETRIEVE = 7


# ----- edit types -----


@dataclass(frozen=True)
class Edit:
    """Base class. Use one of the concrete subtypes below."""

    target: bytes  # op_id


@dataclass(frozen=True)
class ValueEdit(Edit):
    """Change the `value` of a WRITE / UPDATE / REFLECT op.

    The new value is content-addressed; the op's new payload.value_cid and
    inputs_cid follow from the new value automatically.
    """

    new_value: Any = None


@dataclass(frozen=True)
class RetrieveHitsEdit(Edit):
    """Replace the hit set of a RETRIEVE op.

    `new_hits` is a list of (key, value, score) tuples in the order the
    retriever would have returned them.
    """

    new_hits: tuple[tuple[str, Any, float], ...] = ()


@dataclass(frozen=True)
class ScoresEdit(Edit):
    """Replace only the scores of a RETRIEVE op, preserving its hit_cids order."""

    new_scores: tuple[float, ...] = ()


@dataclass(frozen=True)
class AblationEdit(Edit):
    """Remove the op entirely. Downstream ops that depended on it lose that input."""


# ----- result -----


class AffectedReason(Enum):
    EDITED = "edited"
    DROPPED = "dropped"
    DOWNSTREAM_OF_EDIT = "downstream_of_edit"
    DOWNSTREAM_OF_DROP = "downstream_of_drop"


@dataclass
class CounterfactualResult:
    edit: Edit
    edited_op: LoadedOp | None  # None if the edit was an ablation
    new_ops: list[LoadedOp]  # the rewritten trace, in topological order
    affected: dict[bytes, AffectedReason] = field(default_factory=dict)
    requires_reexecution: set[bytes] = field(default_factory=set)

    @property
    def affected_count(self) -> int:
        return len(self.affected)


# ----- entry point -----


def apply_edit(dag: Dag, cas: CasStore, edit: Edit) -> CounterfactualResult:
    """Apply `edit` to the trace described by `dag`, writing any new content-
    addressed blobs to `cas`. Returns a structured result describing the
    divergent trace.
    """
    if edit.target not in dag.by_id:
        raise ValueError(f"edit target {edit.target.hex()} not found in trace")

    target_op = dag.by_id[edit.target]
    affected: dict[bytes, AffectedReason] = {}
    requires_reexecution: set[bytes] = set()

    if isinstance(edit, AblationEdit):
        affected[edit.target] = AffectedReason.DROPPED
        downstream = _transitive_children(dag, edit.target)
        for op_id in downstream:
            affected[op_id] = AffectedReason.DOWNSTREAM_OF_DROP
            if _is_derived(dag.by_id[op_id]):
                requires_reexecution.add(op_id)
        new_ops = [op for op in dag.ops if op.op_id != edit.target]
        return CounterfactualResult(
            edit=edit,
            edited_op=None,
            new_ops=new_ops,
            affected=affected,
            requires_reexecution=requires_reexecution,
        )

    new_op = _apply_value_edit(target_op, edit, cas)
    affected[edit.target] = AffectedReason.EDITED
    downstream = _transitive_children(dag, edit.target)
    for op_id in downstream:
        affected[op_id] = AffectedReason.DOWNSTREAM_OF_EDIT
        if _is_derived(dag.by_id[op_id]):
            requires_reexecution.add(op_id)

    new_ops = [new_op if op.op_id == edit.target else op for op in dag.ops]
    return CounterfactualResult(
        edit=edit,
        edited_op=new_op,
        new_ops=new_ops,
        affected=affected,
        requires_reexecution=requires_reexecution,
    )


# ----- internal helpers -----


def _transitive_children(dag: Dag, root: bytes) -> set[bytes]:
    """All op_ids transitively reachable from `root` via the children graph."""
    seen: set[bytes] = set()
    q: deque[bytes] = deque([root])
    while q:
        op_id = q.popleft()
        for child in dag.children.get(op_id, []):
            if child not in seen:
                seen.add(child)
                q.append(child)
    return seen


def _is_derived(op: LoadedOp) -> bool:
    """An op whose captured content was derived (live, at capture time) from
    upstream ops, and therefore would need re-execution in a counterfactual.

    For v0 (MemoryOp-only), this is REFLECT (driven by its causal_deps) and
    RETRIEVE (against a live retriever). The remaining kinds are
    record-of-fact captures that don't auto-mutate under a counterfactual.
    """
    kind = int(op.payload.get("kind", 0))
    return kind in (_K_REFLECT, _K_RETRIEVE)


def _apply_value_edit(op: LoadedOp, edit: Edit, cas: CasStore) -> LoadedOp:
    """Apply a value-flavored edit (ValueEdit / RetrieveHitsEdit / ScoresEdit)
    to `op`, writing any new blobs to `cas`. Returns the rewritten op.

    The edited op retains its op_id (the counterfactual is "this op, but with
    different content") — only its content-addressed fields change. This
    matches how a user reasons about counterfactuals: "what if THIS op had
    said something different?"
    """
    kind = int(op.payload["kind"])
    new_payload = dict(op.payload)
    new_inputs_value: Any | None = None
    new_outputs_value: Any | None = None

    if isinstance(edit, ValueEdit):
        if kind not in (_K_WRITE, _K_UPDATE, _K_REFLECT):
            raise ValueError(
                f"ValueEdit applies only to WRITE/UPDATE/REFLECT; got kind {kind}"
            )
        new_payload["value_cid"] = _store(edit.new_value, cas, op.inputs_cid.algorithm).to_bytes()
        # Update inputs blob: the captured inputs map carried `value`.
        cur_inputs = cas.get(op.inputs_cid)
        if isinstance(cur_inputs, dict) and "value" in cur_inputs:
            new_inputs_value = {**cur_inputs, "value": edit.new_value}
        # REFLECT also has outputs = the reflected value.
        if kind == _K_REFLECT and op.outputs_cid is not None:
            new_outputs_value = edit.new_value

    elif isinstance(edit, RetrieveHitsEdit):
        if kind != _K_RETRIEVE:
            raise ValueError(f"RetrieveHitsEdit applies only to RETRIEVE; got kind {kind}")
        new_payload["keys"] = [k for (k, _, _) in edit.new_hits]
        new_payload["hit_cids"] = [
            _store_bytes(v, cas, op.inputs_cid.algorithm) for (_, v, _) in edit.new_hits
        ]
        new_payload["scores"] = [float(s) for (_, _, s) in edit.new_hits]
        if op.outputs_cid is not None:
            new_outputs_value = {"hits": list(edit.new_hits)}

    elif isinstance(edit, ScoresEdit):
        if kind != _K_RETRIEVE:
            raise ValueError(f"ScoresEdit applies only to RETRIEVE; got kind {kind}")
        existing_hits = new_payload.get("hit_cids") or []
        if len(edit.new_scores) != len(existing_hits):
            raise ValueError(
                f"ScoresEdit length {len(edit.new_scores)} != "
                f"hit_cids length {len(existing_hits)}"
            )
        new_payload["scores"] = list(edit.new_scores)

    else:
        raise TypeError(f"unsupported edit type: {type(edit).__name__}")

    # Materialize new inputs / outputs blobs if changed.
    new_inputs_cid = (
        _store(new_inputs_value, cas, op.inputs_cid.algorithm)
        if new_inputs_value is not None
        else op.inputs_cid
    )
    new_outputs_cid: Cid | None = op.outputs_cid
    if new_outputs_value is not None:
        new_outputs_cid = _store(new_outputs_value, cas, op.inputs_cid.algorithm)

    return replace(
        op,
        payload=new_payload,
        inputs_cid=new_inputs_cid,
        outputs_cid=new_outputs_cid,
    )


def _store(value: Any, cas: CasStore, algorithm: Any) -> Cid:
    raw = encode_canonical(value)
    cid = compute_cid_from_bytes(raw, algorithm)
    cas.put_bytes(raw)
    return cid


def _store_bytes(value: Any, cas: CasStore, algorithm: Any) -> bytes:
    return _store(value, cas, algorithm).to_bytes()
