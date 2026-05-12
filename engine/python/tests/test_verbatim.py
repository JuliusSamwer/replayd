from pathlib import Path

from replayd._cbor import encode_canonical

from replayd_engine import build_dag, load_trace, replay_verbatim


def test_verbatim_passes_on_clean_trace(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    result = replay_verbatim(dag, trace.cas)
    assert result.ok, [d.detail for d in result.divergences]
    # 5 MemoryOps, all VERBATIM by default in the SDK.
    assert result.ops_replayed_verbatim == 5
    assert result.ops_skipped_advisory == 0


def test_verbatim_detects_value_cid_tampering(small_trace: Path) -> None:
    """Tamper with the inputs blob of a WRITE op so cid(value) != recorded value_cid."""
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    write_op = next(o for o in dag.ops if o.payload["kind"] == 2)
    # Replace the inputs blob with a CBOR-encoded different value, but
    # keep the CID name pointing at the new blob (so integrity passes,
    # but value_cid in the payload no longer matches cid(value)).
    path = trace.cas._path_for(write_op.inputs_cid)
    new_inputs = {"keys": ["a"], "value": {"n": 999}}  # value differs
    path.write_bytes(encode_canonical(new_inputs))
    # Re-load the trace so the in-memory copy reflects the corrupted blob.
    trace2 = load_trace(small_trace)
    dag2 = build_dag(trace2)
    result = replay_verbatim(dag2, trace2.cas)
    assert not result.ok
    assert any(d.kind == "value_cid" for d in result.divergences)
