"""End-to-end capture test:

Open a session, record a mix of MemoryOps, close, then read the Parquet
shard back and verify schema fidelity. This exercises the full SDK
ingest path and validates RFC-0001 §3 + §7 + §11 together.
"""

import json
from pathlib import Path

import pyarrow.parquet as pq

import replayd
from replayd import memory_op, trace
from replayd._cbor import decode
from replayd.cid import Cid
from replayd.ops import AgentOpType, Determinism, MemoryOpKind


def _read_shard(path: Path):
    """Read a single Parquet shard without engaging dataset-level partition inference."""
    return pq.ParquetFile(path).read()


def test_session_writes_header_and_shard(tmp_path: Path) -> None:
    with trace.session(agent_id="test-agent", root=tmp_path):
        memory_op.write(store="episodic", keys=["k1"], value={"summary": "v1"})
        memory_op.write(store="episodic", keys=["k2"], value={"summary": "v2"})
        memory_op.retrieve(
            store="episodic",
            query="summary",
            top_k_requested=2,
            hits=[("k1", {"summary": "v1"}, 0.91), ("k2", {"summary": "v2"}, 0.83)],
        )

    # Header exists and is sane.
    header = json.loads((tmp_path / "trace.json").read_text())
    assert header["op_count"] == 3
    assert header["sealed"] is True
    assert header["hash_algorithm"] == "BLAKE3-256"
    assert header["replayd_spec_version"] == replayd.__version__

    # Exactly one shard.
    shards = list(tmp_path.glob("ops/**/*.parquet"))
    assert len(shards) == 1
    shard = shards[0]
    # Hive partitioning: path includes agent_id=... and date=...
    assert "agent_id=test-agent" in str(shard)
    assert "date=" in str(shard)


def test_session_shard_round_trip(tmp_path: Path) -> None:
    with trace.session(agent_id="test-agent", root=tmp_path):
        memory_op.write(store="episodic", keys=["k1"], value={"summary": "v1"})

    shards = list(tmp_path.glob("ops/**/*.parquet"))
    table = _read_shard(shards[0])
    assert table.num_rows == 1
    row = table.to_pylist()[0]

    # Field types from the canonical schema.
    assert isinstance(row["op_id"], bytes)
    assert len(row["op_id"]) == 16
    assert isinstance(row["trace_id"], bytes)
    assert len(row["trace_id"]) == 16
    assert isinstance(row["span_id"], bytes)
    assert len(row["span_id"]) == 8
    assert row["agent_id"] == "test-agent"
    assert row["type"] == AgentOpType.MEMORY
    assert row["determinism"] == Determinism.VERBATIM
    assert row["seq"] == 0

    # Inputs/env CIDs deserialize and have the right algorithm.
    inputs_cid = Cid.from_bytes(row["inputs_cid"])
    env_cid = Cid.from_bytes(row["env_cid"])
    assert len(inputs_cid.digest) == 32
    assert len(env_cid.digest) == 32

    # Payload is canonical CBOR; decode and confirm shape.
    payload = decode(row["payload_cbor"])
    assert payload["kind"] == MemoryOpKind.WRITE
    assert payload["store"] == "episodic"
    assert payload["keys"] == ["k1"]
    assert "value_cid" in payload


def test_session_blobs_round_trip_through_cas(tmp_path: Path) -> None:
    """The value stored via MemoryOp.write must be retrievable from the CAS
    via the value_cid recorded in the payload. This is the spec's promise."""
    value = {"summary": "the moon is bright"}
    with trace.session(agent_id="test-agent", root=tmp_path):
        op = memory_op.write(store="episodic", keys=["k1"], value=value)

    # Reopen the CAS on the same root; the blob must be retrievable.
    cas = replayd.FilesystemCas(tmp_path)
    assert op.payload.value_cid is not None
    assert cas.get(op.payload.value_cid) == value


def test_session_seq_is_dense_and_monotonic(tmp_path: Path) -> None:
    with trace.session(agent_id="test-agent", root=tmp_path):
        memory_op.write(store="s", keys=["a"], value=1)
        memory_op.write(store="s", keys=["b"], value=2)
        memory_op.write(store="s", keys=["c"], value=3)
        memory_op.delete(store="s", keys=["a"])

    shards = list(tmp_path.glob("ops/**/*.parquet"))
    table = _read_shard(shards[0]).sort_by("seq")
    seqs = table.column("seq").to_pylist()
    assert seqs == [0, 1, 2, 3]


def test_memory_op_outside_session_raises() -> None:
    import pytest

    with pytest.raises(RuntimeError, match="no active replayd session"):
        memory_op.write(store="s", keys=["k"], value=1)
