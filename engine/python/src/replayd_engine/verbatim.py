"""Verbatim replay — RFC-0001 §9.1.

For VERBATIM-tier MemoryOps, re-derive the op's content-addressed payload
fields from the inputs blob and assert byte-equality with the recorded
values. This is the CI gate from week-3 of the v0 roadmap.

What MemoryOps actually mean for "verbatim replay":

  WRITE / UPDATE / REFLECT  — re-hash inputs.value; assert == payload.value_cid.
  UPDATE / DELETE           — if prior_value in inputs, re-hash and assert
                              == payload.prior_value_cid.
  RETRIEVE                  — verify the (hit_cids, scores) lists are
                              length-matched and that hit blobs exist. We
                              cannot re-execute the retriever from a
                              MemoryOp-only trace, so RETRIEVE is downgraded
                              to ADVISORY for verbatim assertions.
  READ / FORGET / LINK      — no replayable derivation; CID integrity
                              (verified by integrity.py) is the assertion.

Future RFCs add LLMOp / ToolOp, which expand the verbatim semantics.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from replayd.cas import CasStore
from replayd.cid import Cid, compute_cid

from .dag import Dag
from .loader import LoadedOp

__all__ = ["ReplayDivergence", "ReplayResult", "replay_verbatim"]


# Mirrors replayd.ops.Determinism without re-importing the enum.
_VERBATIM = 0
_ADVISORY = 1
_NONE = 2

# Mirrors replayd.ops.MemoryOpKind.
_K_READ = 1
_K_WRITE = 2
_K_UPDATE = 3
_K_DELETE = 4
_K_REFLECT = 5
_K_FORGET = 6
_K_RETRIEVE = 7
_K_LINK = 8


@dataclass
class ReplayDivergence:
    op_id: bytes
    kind: str  # e.g. "value_cid"
    expected: Cid
    actual: Cid
    detail: str


@dataclass
class ReplayResult:
    ok: bool = True
    divergences: list[ReplayDivergence] = field(default_factory=list)
    ops_replayed_verbatim: int = 0
    ops_skipped_advisory: int = 0
    ops_skipped_none: int = 0
    ops_skipped_non_memory: int = 0

    def fail(self, div: ReplayDivergence) -> None:
        self.ok = False
        self.divergences.append(div)


def replay_verbatim(dag: Dag, cas: CasStore) -> ReplayResult:
    """Walk the DAG in topological order, asserting byte-equality on
    VERBATIM-tier MemoryOps. Non-VERBATIM ops are counted but not asserted.
    """
    result = ReplayResult()
    for op in dag.ops:
        if op.type != 1:  # AgentOpType.MEMORY
            result.ops_skipped_non_memory += 1
            continue
        if op.determinism == _ADVISORY:
            result.ops_skipped_advisory += 1
            continue
        if op.determinism == _NONE:
            result.ops_skipped_none += 1
            continue
        _replay_memory_op_verbatim(op, cas, result)
    return result


def _replay_memory_op_verbatim(op: LoadedOp, cas: CasStore, result: ReplayResult) -> None:
    kind = int(op.payload["kind"])

    if kind == _K_RETRIEVE:
        # RETRIEVE on a MemoryOp-only trace cannot be verbatim — the retriever
        # is external. The spec marks captured RETRIEVE ops VERBATIM if the
        # adapter has a deterministic retriever; in those cases we'd reach this
        # branch and re-execute. For v0 we treat RETRIEVE-marked-VERBATIM as a
        # structural integrity check on the hit_cids / scores lists.
        _verify_retrieve_structure(op, cas, result)
        result.ops_replayed_verbatim += 1
        return

    if kind in (_K_WRITE, _K_UPDATE, _K_REFLECT):
        _assert_value_cid(op, cas, result)

    if kind in (_K_UPDATE, _K_DELETE):
        _assert_prior_value_cid(op, cas, result)

    # READ, FORGET, LINK: CID integrity (covered in integrity.py) is the
    # complete assertion for verbatim mode. No further derivation possible
    # from the schema alone.

    result.ops_replayed_verbatim += 1


def _assert_value_cid(op: LoadedOp, cas: CasStore, result: ReplayResult) -> None:
    payload_cid_bytes = op.payload.get("value_cid")
    if payload_cid_bytes is None:
        result.fail(
            ReplayDivergence(
                op.op_id,
                "value_cid",
                expected=op.inputs_cid,  # not literally; used as a non-null placeholder
                actual=op.inputs_cid,
                detail=f"kind {op.payload['kind']} requires value_cid but it is absent",
            )
        )
        return
    expected = Cid.from_bytes(payload_cid_bytes)
    inputs = cas.get(op.inputs_cid)
    if "value" not in inputs:
        result.fail(
            ReplayDivergence(
                op.op_id,
                "value_cid",
                expected=expected,
                actual=expected,
                detail="inputs blob has no 'value' field; cannot re-derive value_cid",
            )
        )
        return
    actual = compute_cid(inputs["value"], algorithm=expected.algorithm)
    if actual != expected:
        result.fail(
            ReplayDivergence(
                op.op_id,
                "value_cid",
                expected=expected,
                actual=actual,
                detail="payload.value_cid does not match cid(inputs.value)",
            )
        )


def _assert_prior_value_cid(op: LoadedOp, cas: CasStore, result: ReplayResult) -> None:
    payload_cid_bytes = op.payload.get("prior_value_cid")
    if payload_cid_bytes is None:
        return  # prior_value is optional on UPDATE/DELETE per RFC-0001 §7.2
    expected = Cid.from_bytes(payload_cid_bytes)
    inputs = cas.get(op.inputs_cid)
    if "prior_value" not in inputs:
        return  # captured without prior value materialization — engine can't re-derive
    actual = compute_cid(inputs["prior_value"], algorithm=expected.algorithm)
    if actual != expected:
        result.fail(
            ReplayDivergence(
                op.op_id,
                "prior_value_cid",
                expected=expected,
                actual=actual,
                detail="payload.prior_value_cid does not match cid(inputs.prior_value)",
            )
        )


def _verify_retrieve_structure(op: LoadedOp, cas: CasStore, result: ReplayResult) -> None:
    hit_cids = op.payload.get("hit_cids") or []
    scores = op.payload.get("scores") or []
    if len(hit_cids) != len(scores):
        result.fail(
            ReplayDivergence(
                op.op_id,
                "retrieve.length",
                expected=op.inputs_cid,
                actual=op.inputs_cid,
                detail=f"hit_cids ({len(hit_cids)}) and scores ({len(scores)}) "
                f"have different lengths",
            )
        )
    for raw in hit_cids:
        cid = Cid.from_bytes(raw)
        if not cas.has(cid):
            result.fail(
                ReplayDivergence(
                    op.op_id,
                    "retrieve.hit_blob",
                    expected=cid,
                    actual=cid,
                    detail="retrieved hit blob missing from CAS",
                )
            )
