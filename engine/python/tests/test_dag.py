from dataclasses import replace
from pathlib import Path

import pytest

from replayd_engine import DagError, build_dag, load_trace


def test_real_trace_builds_a_dag(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    assert len(dag.ops) == 5
    # Topo-sort is stable on (session_id, seq) for ops without deps.
    assert [op.seq for op in dag.ops] == [0, 1, 2, 3, 4]


def test_dangling_dependency_is_rejected(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    bad = replace(trace.ops[2], causal_deps=[b"\x00" * 16])  # nonexistent dep
    trace.ops[2] = bad
    with pytest.raises(DagError, match="dangling"):
        build_dag(trace)


def test_cycle_is_rejected(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    # Make op[1] depend on op[2] (was independent), keeping op[2]'s dep on
    # op[1] would require us to add it; create the cycle by mutual deps.
    op1 = trace.ops[1]
    op2 = trace.ops[2]
    trace.ops[1] = replace(op1, causal_deps=[op2.op_id])
    trace.ops[2] = replace(op2, causal_deps=[op1.op_id])
    with pytest.raises(DagError, match="cycle"):
        build_dag(trace)


def test_parent_in_causal_deps_is_rejected(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    # Make op[1].parent_op_id and op[1].causal_deps reference the same op.
    parent = trace.ops[0]
    trace.ops[1] = replace(trace.ops[1], parent_op_id=parent.op_id, causal_deps=[parent.op_id])
    with pytest.raises(DagError, match="parent_op_id appears in causal_deps"):
        build_dag(trace)
