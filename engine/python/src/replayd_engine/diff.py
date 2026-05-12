"""Diff a baseline trace against a counterfactual result.

Produces a structured comparison the viewer can render side-by-side and the
CLI can print as a human summary.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .counterfactual import AffectedReason, CounterfactualResult
from .dag import Dag
from .loader import LoadedOp

__all__ = ["OpDiff", "TraceDiff", "diff"]


@dataclass(frozen=True)
class OpDiff:
    op_id: bytes
    status: str  # "edited" | "dropped" | "affected" | "requires_reexec" | "unchanged"
    seq: int
    kind: int  # MemoryOpKind code
    before: LoadedOp | None
    after: LoadedOp | None
    reason: AffectedReason | None


@dataclass
class TraceDiff:
    ops: list[OpDiff] = field(default_factory=list)

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for d in self.ops:
            counts[d.status] = counts.get(d.status, 0) + 1
        return counts


def diff(baseline_dag: Dag, result: CounterfactualResult) -> TraceDiff:
    """Compare the baseline DAG to a counterfactual result."""
    new_by_id: dict[bytes, LoadedOp] = {op.op_id: op for op in result.new_ops}
    out = TraceDiff()
    for op in baseline_dag.ops:
        reason = result.affected.get(op.op_id)
        if reason is AffectedReason.DROPPED:
            status = "dropped"
            after: LoadedOp | None = None
        elif reason is AffectedReason.EDITED:
            status = "edited"
            after = new_by_id.get(op.op_id)
        elif reason in (
            AffectedReason.DOWNSTREAM_OF_EDIT,
            AffectedReason.DOWNSTREAM_OF_DROP,
        ):
            status = "requires_reexec" if op.op_id in result.requires_reexecution else "affected"
            after = new_by_id.get(op.op_id)
        else:
            status = "unchanged"
            after = new_by_id.get(op.op_id)
        out.ops.append(
            OpDiff(
                op_id=op.op_id,
                status=status,
                seq=op.seq,
                kind=int(op.payload.get("kind", 0)),
                before=op,
                after=after,
                reason=reason,
            )
        )
    return out
