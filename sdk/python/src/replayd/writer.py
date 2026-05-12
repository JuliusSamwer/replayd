"""Parquet writer for AgentOp records.

The Arrow schema is the canonical wire schema for v0.1.0. Storage layout
follows RFC-0001 §11.3:

    <root>/ops/agent_id=<agent>/date=YYYY-MM-DD/<session>-<seq-range>.parquet

For v0, the SDK writes one Parquet shard per session-flush (no rolling).
Future optimization (RFC-0003) will introduce streaming + rolling shards.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ._cbor import encode_canonical
from .ops import AgentOp

__all__ = ["OP_SCHEMA", "write_ops"]


# The canonical Arrow schema for AgentOp records. Field order matches RFC-0001 §3.1.
#
# Notes on encoding choices:
#  - op_id / trace_id are FixedSizeBinary so they sort byte-wise.
#  - causal_deps is List(FixedSizeBinary(16)) — variable-length list of op_ids.
#  - inputs_cid / outputs_cid / env_cid are Binary (variable) because the CID
#    format is length-prefixed and future hash algorithms may produce different
#    digest lengths.
#  - attributes is encoded as a JSON string for v0. Refactor to a typed Arrow
#    map<string, union<...>> is tracked as a future-work item; not blocking v0.
#  - payload is the CBOR-canonical encoding of the subtype-specific payload.
#    The replay engine knows how to decode based on `type`.
OP_SCHEMA = pa.schema(
    [
        pa.field("op_id", pa.binary(16), nullable=False),
        pa.field("parent_op_id", pa.binary(16), nullable=True),
        pa.field("causal_deps", pa.list_(pa.binary(16)), nullable=False),
        pa.field("trace_id", pa.binary(16), nullable=False),
        pa.field("span_id", pa.binary(8), nullable=False),
        pa.field("agent_id", pa.string(), nullable=False),
        pa.field("session_id", pa.uint64(), nullable=False),
        pa.field("ts_unix_ns", pa.uint64(), nullable=False),
        pa.field("seq", pa.uint64(), nullable=False),
        pa.field("type", pa.uint8(), nullable=False),
        pa.field("determinism", pa.uint8(), nullable=False),
        pa.field("inputs_cid", pa.binary(), nullable=False),
        pa.field("outputs_cid", pa.binary(), nullable=True),
        pa.field("env_cid", pa.binary(), nullable=False),
        pa.field("attributes_json", pa.string(), nullable=False),
        pa.field("payload_cbor", pa.binary(), nullable=False),
    ]
)


def _ops_to_arrays(ops: list[AgentOp]) -> dict[str, list[Any]]:
    cols: dict[str, list[Any]] = {f.name: [] for f in OP_SCHEMA}
    for op in ops:
        cols["op_id"].append(op.op_id)
        cols["parent_op_id"].append(op.parent_op_id)
        cols["causal_deps"].append(op.causal_deps)
        cols["trace_id"].append(op.trace_id)
        cols["span_id"].append(op.span_id)
        cols["agent_id"].append(op.agent_id)
        cols["session_id"].append(op.session_id)
        cols["ts_unix_ns"].append(op.ts_unix_ns)
        cols["seq"].append(op.seq)
        cols["type"].append(int(op.type))
        cols["determinism"].append(int(op.determinism))
        cols["inputs_cid"].append(op.inputs_cid.to_bytes())
        cols["outputs_cid"].append(op.outputs_cid.to_bytes() if op.outputs_cid else None)
        cols["env_cid"].append(op.env_cid.to_bytes())
        cols["attributes_json"].append(json.dumps(op.attributes, sort_keys=True))
        cols["payload_cbor"].append(encode_canonical(op.payload.to_canonical_dict()))
    return cols


def write_ops(ops: list[AgentOp], root: Path) -> Path:
    """Write a batch of ops to a Parquet shard under the Hive-partitioned layout.

    Returns the path to the written shard.
    """
    if not ops:
        raise ValueError("write_ops called with empty op list")

    agent_id = ops[0].agent_id
    session_id = ops[0].session_id
    if not all(op.agent_id == agent_id and op.session_id == session_id for op in ops):
        raise ValueError("write_ops requires all ops to share agent_id and session_id")

    seq_min = min(op.seq for op in ops)
    seq_max = max(op.seq for op in ops)
    ts_first = datetime.fromtimestamp(ops[0].ts_unix_ns / 1e9, tz=UTC)
    date_part = ts_first.strftime("%Y-%m-%d")

    shard_dir = root / "ops" / f"agent_id={agent_id}" / f"date={date_part}"
    shard_dir.mkdir(parents=True, exist_ok=True)
    shard_path = shard_dir / f"{session_id:016x}-{seq_min:08x}-{seq_max:08x}.parquet"

    table = pa.table(_ops_to_arrays(ops), schema=OP_SCHEMA)
    pq.write_table(  # type: ignore[no-untyped-call]
        table,
        shard_path,
        compression="zstd",
        compression_level=3,
        use_dictionary=True,
    )
    return shard_path
