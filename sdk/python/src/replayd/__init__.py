"""Replayd — reference Python SDK.

The public surface for v0.1.0:

    replayd.trace.session(...)       — open a capture session
    replayd.memory_op.write(...)     — record memory operations
    replayd.memory_op.retrieve(...)
    replayd.memory_op.update(...)
    replayd.memory_op.delete(...)
    replayd.memory_op.read(...)
    replayd.memory_op.reflect(...)
    replayd.memory_op.forget(...)
    replayd.memory_op.link(...)

The capture writes Parquet shards under the directory passed as `root`,
content-addressed payloads under `<root>/cas/`, and a `trace.json` header.
"""

from . import memory_op, trace
from ._version import __version__
from .cas import FilesystemCas
from .cid import Cid, HashAlgorithm, compute_cid
from .env import EnvRecord, ModelIdentity, SamplerConfig, ToolSpec
from .ops import AgentOp, AgentOpType, Determinism, MemoryOpKind, MemoryOpPayload, QueryKind
from .session import Session, current_session

__all__ = [
    "AgentOp",
    "AgentOpType",
    "Cid",
    "Determinism",
    "EnvRecord",
    "FilesystemCas",
    "HashAlgorithm",
    "MemoryOpKind",
    "MemoryOpPayload",
    "ModelIdentity",
    "QueryKind",
    "SamplerConfig",
    "Session",
    "ToolSpec",
    "__version__",
    "compute_cid",
    "current_session",
    "memory_op",
    "trace",
]
