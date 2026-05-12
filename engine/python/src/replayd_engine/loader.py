"""Trace loader: read trace.json + Parquet shards into in-memory ops.

A loaded trace is a list of LoadedOp records, ordered by (session_id, seq).
The CAS is exposed for downstream verification.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from replayd._cbor import decode as cbor_decode
from replayd.cas import FilesystemCas
from replayd.cid import Cid

__all__ = ["LoadedOp", "Trace", "load_trace"]


@dataclass(frozen=True)
class LoadedOp:
    """An AgentOp as read from a Parquet shard. Mirrors the wire schema directly."""

    op_id: bytes
    parent_op_id: bytes | None
    causal_deps: list[bytes]
    trace_id: bytes
    span_id: bytes
    agent_id: str
    session_id: int
    ts_unix_ns: int
    seq: int
    type: int
    determinism: int
    inputs_cid: Cid
    outputs_cid: Cid | None
    env_cid: Cid
    attributes: dict[str, Any]
    payload: dict[str, Any]  # decoded canonical-CBOR


@dataclass
class Trace:
    """A fully-loaded trace."""

    root: Path
    header: dict[str, Any]
    cas: FilesystemCas
    ops: list[LoadedOp]


def load_trace(root: Path) -> Trace:
    """Load a trace from disk.

    Reads the header, opens the CAS, walks every Parquet shard under
    ops/**/*.parquet, decodes each row into a LoadedOp, and returns a Trace
    sorted by (session_id, seq).
    """
    root = Path(root)
    header_path = root / "trace.json"
    if not header_path.exists():
        raise FileNotFoundError(f"no trace.json at {root}")
    header = json.loads(header_path.read_text())

    cas = FilesystemCas(root)
    ops: list[LoadedOp] = []
    for shard in sorted(root.glob("ops/**/*.parquet")):
        table = pq.ParquetFile(shard).read()  # type: ignore[no-untyped-call]
        for row in table.to_pylist():
            ops.append(_row_to_loaded_op(row))
    ops.sort(key=lambda o: (o.session_id, o.seq))
    return Trace(root=root, header=header, cas=cas, ops=ops)


def _row_to_loaded_op(row: dict[str, Any]) -> LoadedOp:
    return LoadedOp(
        op_id=row["op_id"],
        parent_op_id=row["parent_op_id"],
        causal_deps=list(row["causal_deps"]),
        trace_id=row["trace_id"],
        span_id=row["span_id"],
        agent_id=row["agent_id"],
        session_id=int(row["session_id"]),
        ts_unix_ns=int(row["ts_unix_ns"]),
        seq=int(row["seq"]),
        type=int(row["type"]),
        determinism=int(row["determinism"]),
        inputs_cid=Cid.from_bytes(row["inputs_cid"]),
        outputs_cid=Cid.from_bytes(row["outputs_cid"]) if row["outputs_cid"] else None,
        env_cid=Cid.from_bytes(row["env_cid"]),
        attributes=json.loads(row["attributes_json"]),
        payload=cbor_decode(row["payload_cbor"]),
    )
