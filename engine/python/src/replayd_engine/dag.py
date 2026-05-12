"""DAG construction and validation.

Builds the directed-acyclic dependency graph from a Trace's ops, validates
the spec's structural invariants (RFC-0001 §3.3):

  - No cycles.
  - No dangling dependencies (every dep op_id refers to an op in the trace).
  - parent_op_id MUST NOT also appear in causal_deps for the same op.

Returns a topologically-ordered list of ops, ready for replay scheduling.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .loader import LoadedOp, Trace

__all__ = ["Dag", "DagError", "build_dag"]


class DagError(Exception):
    """Raised when a trace violates the DAG invariants."""


@dataclass
class Dag:
    """A validated DAG view over a Trace."""

    ops: list[LoadedOp]  # topologically ordered
    by_id: dict[bytes, LoadedOp]
    children: dict[bytes, list[bytes]]  # op_id -> list of ops that depend on it

    def dependencies_of(self, op: LoadedOp) -> set[bytes]:
        deps: set[bytes] = set(op.causal_deps)
        if op.parent_op_id is not None:
            deps.add(op.parent_op_id)
        return deps


def build_dag(trace: Trace) -> Dag:
    """Validate the trace's DAG and return a topologically-ordered view.

    Raises DagError on any structural violation.
    """
    by_id: dict[bytes, LoadedOp] = {}
    for op in trace.ops:
        if op.op_id in by_id:
            raise DagError(f"duplicate op_id: {op.op_id.hex()}")
        by_id[op.op_id] = op

    # Check parent/causal_deps invariants per-op.
    for op in trace.ops:
        deps = list(op.causal_deps)
        if op.parent_op_id is not None:
            if op.parent_op_id in op.causal_deps:
                raise DagError(
                    f"op {op.op_id.hex()}: parent_op_id appears in causal_deps "
                    f"(RFC-0001 §3.2 forbids double-counting)"
                )
            deps.append(op.parent_op_id)
        for d in deps:
            if d not in by_id:
                raise DagError(
                    f"op {op.op_id.hex()}: dangling dependency on {d.hex()} (not present in trace)"
                )

    # Build reverse-edge index for downstream-impact computation.
    children: dict[bytes, list[bytes]] = defaultdict(list)
    for op in trace.ops:
        if op.parent_op_id is not None:
            children[op.parent_op_id].append(op.op_id)
        for d in op.causal_deps:
            children[d].append(op.op_id)

    # Topological sort via Kahn's algorithm — detects cycles.
    indegree: dict[bytes, int] = {op_id: 0 for op_id in by_id}
    for op in trace.ops:
        dep_set: set[bytes] = set(op.causal_deps)
        if op.parent_op_id is not None:
            dep_set.add(op.parent_op_id)
        indegree[op.op_id] = len(dep_set)

    # Tie-break by (session_id, seq) for deterministic ordering.
    queue: list[bytes] = [op_id for op_id, d in indegree.items() if d == 0]
    queue.sort(key=lambda op_id: (by_id[op_id].session_id, by_id[op_id].seq))
    ordered: list[LoadedOp] = []
    while queue:
        op_id = queue.pop(0)
        ordered.append(by_id[op_id])
        next_ready: list[bytes] = []
        for child_id in children.get(op_id, []):
            indegree[child_id] -= 1
            if indegree[child_id] == 0:
                next_ready.append(child_id)
        next_ready.sort(key=lambda op_id: (by_id[op_id].session_id, by_id[op_id].seq))
        queue = next_ready + queue
        queue.sort(key=lambda op_id: (by_id[op_id].session_id, by_id[op_id].seq))

    if len(ordered) != len(trace.ops):
        unresolved = [op_id.hex() for op_id, d in indegree.items() if d > 0]
        raise DagError(f"cycle detected; unresolved ops: {unresolved[:5]}")

    return Dag(ops=ordered, by_id=by_id, children=dict(children))
