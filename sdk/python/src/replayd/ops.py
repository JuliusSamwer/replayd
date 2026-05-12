"""AgentOp and MemoryOp data structures.

Mirrors RFC-0001 §3 (AgentOp) and §7 (MemoryOp). These are in-memory record
types; the wire form is Arrow/Parquet (see writer.py) and CBOR-canonical for
content-addressed payloads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

from .cid import Cid

__all__ = [
    "AgentOp",
    "AgentOpType",
    "Determinism",
    "MemoryOpKind",
    "MemoryOpPayload",
    "QueryKind",
]


class AgentOpType(IntEnum):
    """RFC-0001 §3.2 type discriminant.

    Codes 6-127 are reserved for future spec subtypes; 128-255 for vendor
    extensions. Code 0 MUST NOT be used.
    """

    MEMORY = 1
    TOOL = 2  # reserved, not yet specified
    LLM = 3  # reserved
    PLAN = 4  # reserved
    AGENT_SPAWN = 5  # reserved


class Determinism(IntEnum):
    """RFC-0001 §9 determinism tiers."""

    VERBATIM = 0
    ADVISORY = 1
    NONE = 2


class MemoryOpKind(IntEnum):
    """RFC-0001 §7.1 MemoryOp kinds."""

    READ = 1
    WRITE = 2
    UPDATE = 3
    DELETE = 4
    REFLECT = 5
    FORGET = 6
    RETRIEVE = 7
    LINK = 8


class QueryKind(IntEnum):
    """RFC-0001 §7.2 retrieval query kinds."""

    TEXT = 1
    EMBEDDING = 2
    HYBRID = 3


@dataclass
class MemoryOpPayload:
    """Payload of a MemoryOp. See RFC-0001 §7.2."""

    kind: MemoryOpKind
    store: str
    keys: list[str] = field(default_factory=list)
    value_cid: Cid | None = None
    prior_value_cid: Cid | None = None
    query_cid: Cid | None = None
    query_kind: QueryKind | None = None
    hit_cids: list[Cid] | None = None
    scores: list[float] | None = None
    top_k_requested: int | None = None
    policy_id: str | None = None
    from_keys: list[str] | None = None
    to_keys: list[str] | None = None
    link_type: str | None = None
    link_metadata_cid: Cid | None = None

    def to_canonical_dict(self) -> dict[str, Any]:
        """Serialize to a dict suitable for canonical CBOR encoding.

        Only present fields are included (omitted == None). This is what
        gets content-addressed for the op's `payload_cid`-equivalent — note
        that in RFC-0001 the payload travels in its own Arrow column, not
        a separate CAS blob. This helper is here mainly for tests and the
        CBOR-encoded payload column in the Parquet writer.
        """
        result: dict[str, Any] = {
            "kind": int(self.kind),
            "store": self.store,
            "keys": list(self.keys),
        }
        if self.value_cid is not None:
            result["value_cid"] = self.value_cid.to_bytes()
        if self.prior_value_cid is not None:
            result["prior_value_cid"] = self.prior_value_cid.to_bytes()
        if self.query_cid is not None:
            result["query_cid"] = self.query_cid.to_bytes()
        if self.query_kind is not None:
            result["query_kind"] = int(self.query_kind)
        if self.hit_cids is not None:
            result["hit_cids"] = [c.to_bytes() for c in self.hit_cids]
        if self.scores is not None:
            result["scores"] = list(self.scores)
        if self.top_k_requested is not None:
            result["top_k_requested"] = self.top_k_requested
        if self.policy_id is not None:
            result["policy_id"] = self.policy_id
        if self.from_keys is not None:
            result["from_keys"] = list(self.from_keys)
        if self.to_keys is not None:
            result["to_keys"] = list(self.to_keys)
        if self.link_type is not None:
            result["link_type"] = self.link_type
        if self.link_metadata_cid is not None:
            result["link_metadata_cid"] = self.link_metadata_cid.to_bytes()
        return result


@dataclass
class AgentOp:
    """A single captured operation. See RFC-0001 §3.

    `payload` carries subtype-specific data (e.g., `MemoryOpPayload`).
    `attributes` is an OTel-compatible attribute bag.
    """

    op_id: bytes  # 16 bytes, UUIDv7
    trace_id: bytes  # 16 bytes
    span_id: bytes  # 8 bytes
    agent_id: str
    session_id: int
    ts_unix_ns: int
    seq: int
    type: AgentOpType
    inputs_cid: Cid
    env_cid: Cid
    determinism: Determinism
    payload: MemoryOpPayload  # union[MemoryOpPayload, ToolOpPayload, ...] in future
    causal_deps: list[bytes] = field(default_factory=list)
    parent_op_id: bytes | None = None
    outputs_cid: Cid | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
