"""CAS integrity verification.

For every op in the trace, verify that the recorded inputs_cid, outputs_cid,
and env_cid resolve to blobs in the CAS, and that those blobs hash to the
recorded digests. This is the spec's round-trip contract (RFC-0001 §6.5).

Run before verbatim replay: if integrity fails, replay is meaningless.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from replayd.cas import CasStore
from replayd.cid import Cid, compute_cid_from_bytes

from .dag import Dag
from .loader import LoadedOp

__all__ = ["IntegrityIssue", "IntegrityReport", "verify_integrity"]


@dataclass
class IntegrityIssue:
    op_id: bytes
    field: str  # "inputs_cid" | "outputs_cid" | "env_cid"
    expected: Cid
    detail: str

    def __str__(self) -> str:
        return f"op {self.op_id.hex()}: {self.field} → {self.detail}"


@dataclass
class IntegrityReport:
    ok: bool = True
    issues: list[IntegrityIssue] = field(default_factory=list)
    ops_checked: int = 0
    blobs_checked: int = 0

    def fail(self, issue: IntegrityIssue) -> None:
        self.ok = False
        self.issues.append(issue)


def verify_integrity(dag: Dag, cas: CasStore) -> IntegrityReport:
    """Verify CID integrity for every op in the DAG."""
    report = IntegrityReport()
    checked_blobs: set[bytes] = set()

    for op in dag.ops:
        report.ops_checked += 1
        _verify_one(op, "inputs_cid", op.inputs_cid, cas, report, checked_blobs)
        if op.outputs_cid is not None:
            _verify_one(op, "outputs_cid", op.outputs_cid, cas, report, checked_blobs)
        _verify_one(op, "env_cid", op.env_cid, cas, report, checked_blobs)

    report.blobs_checked = len(checked_blobs)
    return report


def _verify_one(
    op: LoadedOp,
    field: str,
    cid: Cid,
    cas: CasStore,
    report: IntegrityReport,
    seen: set[bytes],
) -> None:
    key = cid.to_bytes()
    if key in seen:
        return  # already verified
    seen.add(key)

    if not cas.has(cid):
        report.fail(IntegrityIssue(op.op_id, field, cid, "blob missing from CAS"))
        return
    raw = cas.get_bytes(cid)
    actual = compute_cid_from_bytes(raw, cid.algorithm)
    if actual != cid:
        report.fail(
            IntegrityIssue(
                op.op_id,
                field,
                cid,
                f"hash mismatch: recomputed {actual.hex()} vs recorded {cid.hex()}",
            )
        )
