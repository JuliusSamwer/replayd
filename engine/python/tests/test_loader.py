from pathlib import Path

from replayd_engine import load_trace


def test_load_round_trips_a_real_trace(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    assert len(trace.ops) == 5
    assert trace.header["op_count"] == 5
    assert trace.header["sealed"] is True

    # Ops come back ordered by (session_id, seq).
    seqs = [op.seq for op in trace.ops]
    assert seqs == sorted(seqs)
    assert seqs == [0, 1, 2, 3, 4]


def test_loaded_payload_is_decoded_cbor(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    first = trace.ops[0]
    assert first.payload["kind"] == 2  # WRITE
    assert first.payload["store"] == "episodic"
    assert first.payload["keys"] == ["a"]
    assert isinstance(first.payload["value_cid"], bytes)
