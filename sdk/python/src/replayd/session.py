"""Session lifecycle and capture state.

A `Session` is the unit of capture. It owns:
  - the trace_id and session_id
  - the CAS store
  - the in-memory buffer of ops
  - the current env_cid (changes when the env mutates)
  - the seq counter
  - the trace header (trace.json)

Use via `replayd.trace.session(...)` rather than instantiating directly.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .cas import FilesystemCas
from .cid import Cid
from .env import EnvRecord
from .ops import AgentOp, AgentOpType, Determinism, MemoryOpPayload
from .writer import write_ops

__all__ = ["Session", "current_session"]


# Per-async-context active session. Used by memory_op.* to find the current
# capture target without threading it through every call site.
_current: ContextVar[Session | None] = ContextVar("replayd_current_session", default=None)


def current_session() -> Session | None:
    """Return the currently-active session, or None if no capture is active."""
    return _current.get()


class Session:
    """A capture session.

    Not thread-safe across processes; thread-safe within a single Python
    process via an internal lock on the op buffer.
    """

    def __init__(
        self,
        *,
        agent_id: str,
        root: Path,
        env: EnvRecord,
        replayd_version: str,
        trace_id: bytes | None = None,
    ):
        self.agent_id = agent_id
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.cas = FilesystemCas(self.root)
        self.trace_id = trace_id or secrets.token_bytes(16)
        self.session_id = int.from_bytes(secrets.token_bytes(8), "big")
        self.env = env
        self.env_cid: Cid = env.store(self.cas)
        self.replayd_version = replayd_version

        self._ops: list[AgentOp] = []
        self._seq: int = 0
        self._lock = threading.Lock()
        self._token: Any = None
        self._created_at = datetime.now(UTC)
        self._sealed = False

    # ----- context-manager protocol -----

    def __enter__(self) -> Session:
        self._token = _current.set(self)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            self.flush()
        finally:
            _current.reset(self._token)

    # ----- capture API -----

    def record_memory_op(
        self,
        payload: MemoryOpPayload,
        *,
        inputs: Any,
        outputs: Any | None = None,
        determinism: Determinism = Determinism.VERBATIM,
        parent_op_id: bytes | None = None,
        causal_deps: list[bytes] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> AgentOp:
        """Record a MemoryOp.

        `inputs` and `outputs` are the Python values for which CIDs will be
        computed. They are stored in the CAS.
        """
        from ._ids import uuid7_bytes  # local import to avoid cycle on package import

        inputs_cid = self.cas.put(inputs)
        outputs_cid = self.cas.put(outputs) if outputs is not None else None

        with self._lock:
            seq = self._seq
            self._seq += 1
            op = AgentOp(
                op_id=uuid7_bytes(),
                parent_op_id=parent_op_id,
                causal_deps=list(causal_deps) if causal_deps else [],
                trace_id=self.trace_id,
                span_id=secrets.token_bytes(8),
                agent_id=self.agent_id,
                session_id=self.session_id,
                ts_unix_ns=time.time_ns(),
                seq=seq,
                type=AgentOpType.MEMORY,
                inputs_cid=inputs_cid,
                outputs_cid=outputs_cid,
                env_cid=self.env_cid,
                determinism=determinism,
                payload=payload,
                attributes=dict(attributes) if attributes else {},
            )
            self._ops.append(op)
            return op

    # ----- finalization -----

    def flush(self) -> Path | None:
        """Write the buffered ops to a Parquet shard and the trace header.

        Returns the shard path, or None if no ops were recorded.
        """
        with self._lock:
            ops = list(self._ops)
            if not ops:
                self._write_header(0)
                return None
            shard_path = write_ops(ops, self.root)
            self._write_header(len(ops))
            self._sealed = True
            return shard_path

    def _write_header(self, op_count: int) -> None:
        header = {
            "replayd_spec_version": self.replayd_version,
            "trace_id": self.trace_id.hex(),
            "hash_algorithm": "BLAKE3-256",
            "created_at": self._created_at.isoformat().replace("+00:00", "Z"),
            "writer": {"name": "replayd-python", "version": self.replayd_version},
            "agents": [
                {
                    "agent_id": self.agent_id,
                    "first_seen_at": self._created_at.isoformat().replace("+00:00", "Z"),
                }
            ],
            "session_count": 1,
            "op_count": op_count,
            "sealed": True,
        }
        # The header is per-trace; if the same trace_id is reopened in a
        # future session, the header should be merged. v0 writes the header
        # idempotently per-session; trace federation is a future RFC.
        path = self.root / "trace.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(header, indent=2, sort_keys=True))
        os.replace(tmp, path)
