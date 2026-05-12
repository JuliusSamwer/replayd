"""The three CoALA stores plus the underlying MemoryItem with Zep-style
temporal bi-validity.

Each store is a thin wrapper around an in-process dict plus an embedding
index. Every mutation emits one MemoryOp via the active Replayd session,
so the full state is reconstructible from the captured trace.

Key invariants (from RFC-0001 + the architecture):

  - UPDATE is non-destructive: the old item is marked `superseded_at`
    and a new item is created with a back-link via a SUPERSEDED_BY link
    op (Zep / Graphiti, arXiv:2501.13956). The replay engine can walk
    the link graph to reconstruct the bi-temporal history.
  - DELETE is reserved for user-explicit deletion (privacy / right to
    be forgotten). It tombstones the item.
  - FORGET is policy-driven eviction and propagates through the link
    graph to derived semantic memories.
  - WRITE assigns an `importance` score in [0, 1]. Defaults to 0.5;
    callers SHOULD score explicitly.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from replayd import memory_op


@dataclass
class MemoryItem:
    """One memory cell.

    The `key` is stable across updates (it's the "this idea" identifier);
    a new generation is created on UPDATE via the temporal-bivalidity
    pattern, but the key persists. The (key, generation) pair is unique.
    """

    key: str
    text: str
    embedding: list[float]
    importance: float = 0.5  # [0, 1]
    valid_from_ns: int = field(default_factory=time.time_ns)
    superseded_at_ns: int | None = None
    generation: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    # The op_id of the MemoryOp that produced this item. Used downstream so
    # reflections can wire causal_deps correctly for counterfactual replay.
    producing_op_id: bytes | None = field(default=None, compare=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.superseded_at_ns is None

    def to_dict(self) -> dict[str, Any]:
        """Canonical dict form, suitable for content-addressing via MemoryOp."""
        return {
            "key": self.key,
            "text": self.text,
            "importance": self.importance,
            "valid_from_ns": self.valid_from_ns,
            "superseded_at_ns": self.superseded_at_ns,
            "generation": self.generation,
            "metadata": dict(self.metadata),
        }


class MemoryStore:
    """One CoALA store. Three are instantiated by the agent: working / episodic / semantic.

    The store name flows through to the Replayd `MemoryOp.store` field, so a
    captured trace clearly distinguishes which store each op touched.
    """

    def __init__(self, name: str, embed_dim: int):
        self.name = name
        self.embed_dim = embed_dim
        # Key -> current (active) item.
        self._active: dict[str, MemoryItem] = {}
        # Key -> list of historical items, in generation order. Last is current.
        self._history: dict[str, list[MemoryItem]] = {}

    # ----- mutations -----

    def write(
        self, text: str, embedding: list[float], importance: float = 0.5, **metadata: Any
    ) -> MemoryItem:
        """Create a new memory. Emits a WRITE MemoryOp."""
        key = f"{self.name}:{uuid.uuid4().hex[:12]}"
        item = MemoryItem(
            key=key,
            text=text,
            embedding=list(embedding),
            importance=float(importance),
            metadata=dict(metadata),
        )
        self._active[key] = item
        self._history[key] = [item]
        op = memory_op.write(
            store=self.name,
            keys=[key],
            value=item.to_dict(),
            attributes={"replayd.researcher.importance": importance},
        )
        item.producing_op_id = op.op_id
        return item

    def update(
        self, key: str, text: str, embedding: list[float], importance: float | None = None
    ) -> MemoryItem:
        """Non-destructive update (Zep temporal bi-validity).

        The old generation gets a `superseded_at_ns` stamp; a new generation
        is created. A SUPERSEDED_BY link is emitted so the replay engine can
        traverse the temporal chain.
        """
        prior = self._require(key)
        now_ns = time.time_ns()
        prior.superseded_at_ns = now_ns
        new_item = MemoryItem(
            key=key,
            text=text,
            embedding=list(embedding),
            importance=prior.importance if importance is None else float(importance),
            valid_from_ns=now_ns,
            generation=prior.generation + 1,
            metadata=dict(prior.metadata),
        )
        self._active[key] = new_item
        self._history[key].append(new_item)

        op = memory_op.update(
            store=self.name,
            keys=[key],
            value=new_item.to_dict(),
            prior_value=prior.to_dict(),
            attributes={"replayd.researcher.generation": new_item.generation},
        )
        new_item.producing_op_id = op.op_id
        # Temporal back-link from the new generation to the prior. The replay
        # engine can walk this to reconstruct bi-temporal history.
        memory_op.link(
            store=self.name,
            from_keys=[f"{key}#g{new_item.generation}"],
            to_keys=[f"{key}#g{prior.generation}"],
            link_type="superseded_by",
        )
        return new_item

    def delete(self, key: str) -> None:
        prior = self._require(key)
        memory_op.delete(store=self.name, keys=[key], prior_value=prior.to_dict())
        del self._active[key]

    def forget(self, key: str, policy_id: str) -> None:
        """Policy-driven eviction. Semantically distinct from DELETE."""
        if key in self._active:
            memory_op.forget(store=self.name, keys=[key], policy_id=policy_id)
            del self._active[key]

    # ----- access -----

    def get(self, key: str) -> MemoryItem:
        return self._require(key)

    def all_active(self) -> list[MemoryItem]:
        return list(self._active.values())

    def history(self, key: str) -> list[MemoryItem]:
        return list(self._history.get(key, []))

    def __len__(self) -> int:
        return len(self._active)

    def __contains__(self, key: str) -> bool:
        return key in self._active

    def _require(self, key: str) -> MemoryItem:
        if key not in self._active:
            raise KeyError(f"no active item with key={key!r} in store={self.name!r}")
        return self._active[key]
