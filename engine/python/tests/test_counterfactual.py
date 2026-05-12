"""Counterfactual replay tests.

Covers value edits, retrieve-hits edits, scores edits, ablation, and the
downstream-affected propagation through causal_deps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from replayd_engine import (
    AblationEdit,
    AffectedReason,
    RetrieveHitsEdit,
    ScoresEdit,
    ValueEdit,
    apply_edit,
    build_dag,
    diff,
    load_trace,
)


def _kind(op):  # type: ignore[no-untyped-def]
    return int(op.payload["kind"])


def test_value_edit_rewrites_cids(small_trace: Path) -> None:
    """Editing a WRITE op's value produces a new value_cid and inputs_cid;
    the op_id is preserved (the counterfactual is THIS op with different
    content, not a different op)."""
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    write_op = next(o for o in dag.ops if _kind(o) == 2)
    result = apply_edit(
        dag,
        trace.cas,
        ValueEdit(target=write_op.op_id, new_value={"n": 999}),
    )
    assert result.edited_op is not None
    assert result.edited_op.op_id == write_op.op_id
    assert result.edited_op.payload["value_cid"] != write_op.payload["value_cid"]
    assert result.edited_op.inputs_cid != write_op.inputs_cid


def test_value_edit_blob_is_recoverable_from_cas(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    write_op = next(o for o in dag.ops if _kind(o) == 2)
    new_value = {"n": 42, "tag": "edited"}
    result = apply_edit(
        dag, trace.cas, ValueEdit(target=write_op.op_id, new_value=new_value)
    )
    # The new value_cid is content-addressed; the blob is in the CAS.
    from replayd.cid import Cid

    assert result.edited_op is not None
    new_cid = Cid.from_bytes(result.edited_op.payload["value_cid"])
    assert trace.cas.has(new_cid)
    assert trace.cas.get(new_cid) == new_value


def test_value_edit_rejects_wrong_kind(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    delete_op = next(o for o in dag.ops if _kind(o) == 4)
    with pytest.raises(ValueError, match="ValueEdit applies only"):
        apply_edit(dag, trace.cas, ValueEdit(target=delete_op.op_id, new_value={"x": 1}))


def test_retrieve_hits_edit_replaces_hits(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    retrieve_op = next(o for o in dag.ops if _kind(o) == 7)
    new_hits = (
        ("c", {"n": 50}, 0.99),
        ("d", {"n": 51}, 0.80),
    )
    result = apply_edit(
        dag,
        trace.cas,
        RetrieveHitsEdit(target=retrieve_op.op_id, new_hits=new_hits),
    )
    assert result.edited_op is not None
    new_payload = result.edited_op.payload
    assert new_payload["keys"] == ["c", "d"]
    assert len(new_payload["hit_cids"]) == 2
    assert new_payload["scores"] == [0.99, 0.80]


def test_scores_edit_must_match_hit_count(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    retrieve_op = next(o for o in dag.ops if _kind(o) == 7)
    with pytest.raises(ValueError, match="length"):
        apply_edit(
            dag,
            trace.cas,
            ScoresEdit(target=retrieve_op.op_id, new_scores=(0.5, 0.4, 0.3)),
        )


def test_ablation_drops_target_and_propagates(small_trace: Path) -> None:
    """Drop a WRITE op; the dropped op is gone from the new trace and the
    downstream set is marked affected. For this MemoryOp-only fixture, ops
    are independent record-of-fact captures, so the only affected entry is
    the edited op itself (downstream is empty)."""
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    target = dag.ops[0]
    result = apply_edit(dag, trace.cas, AblationEdit(target=target.op_id))
    assert result.edited_op is None
    assert len(result.new_ops) == len(dag.ops) - 1
    assert target.op_id not in {op.op_id for op in result.new_ops}
    assert result.affected[target.op_id] is AffectedReason.DROPPED


def test_diff_summary_reflects_edit(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    write_op = next(o for o in dag.ops if _kind(o) == 2)
    result = apply_edit(
        dag, trace.cas, ValueEdit(target=write_op.op_id, new_value={"n": 9})
    )
    d = diff(dag, result)
    summary = d.summary()
    assert summary.get("edited", 0) == 1
    # Remaining ops are unchanged (this fixture has no derived ops sharing
    # causal_deps with the edited op).
    assert summary.get("unchanged", 0) + summary.get("affected", 0) + summary.get(
        "requires_reexec", 0
    ) == len(dag.ops) - 1


def test_downstream_propagation_with_reflect(tmp_path: Path) -> None:
    """Build a trace where a REFLECT op has a WRITE op in its causal_deps,
    then edit the WRITE: the REFLECT must land in requires_reexecution."""
    from replayd import memory_op, trace

    with trace.session(agent_id="t", root=tmp_path):
        w = memory_op.write(store="ep", keys=["a"], value={"n": 1})
        memory_op.write(store="ep", keys=["b"], value={"n": 2})
        memory_op.reflect(
            store="ep",
            keys=["summary"],
            value={"summary": "n=1+2=3"},
            policy_id="naive@v0",
            causal_deps=[w.op_id],
        )

    loaded = load_trace(tmp_path)
    dag = build_dag(loaded)
    write_op = next(o for o in dag.ops if _kind(o) == 2)
    result = apply_edit(
        dag, loaded.cas, ValueEdit(target=write_op.op_id, new_value={"n": 999})
    )
    # The REFLECT op should be in requires_reexecution because it's derived
    # AND downstream of the edit.
    reflect_op = next(o for o in dag.ops if _kind(o) == 5)
    assert reflect_op.op_id in result.requires_reexecution
    # The other independent WRITE is unaffected.
    other_writes = [o for o in dag.ops if _kind(o) == 2 and o.op_id != write_op.op_id]
    for o in other_writes:
        assert o.op_id not in result.affected
