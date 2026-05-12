"""Forgetting policy + layered tombstoning.

The default policy is `importance * recency_factor < threshold` -> FORGET.
This is the agent-memory analog of Ebbinghaus's forgetting curve, but
tied to Zep-style validity time rather than a separate decay clock.

SSGM-inspired (arXiv:2603.11768) layered tombstoning:
when an episodic memory is forgotten, the forgetter walks the LINK graph
to find derived semantic memories that referenced it. Those derived
memories get a `forget_propagated` link to the original tombstone. The
replay engine's counterfactual logic can use this to ablate not just
the leaf memory but the entire derivation subgraph.

In v0, the link-graph walk is local to the in-process agent state. A
production-grade implementation would walk the captured trace's link
graph via the replay engine.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from .stores import MemoryItem, MemoryStore


@dataclass
class ForgetPolicy:
    threshold: float = 0.15
    recency_lambda: float = 1e-9  # 1 / (~30 days in ns) — same units as retriever
    policy_id: str = "researcher.forgetter.v1"


class Forgetter:
    def __init__(self, policy: ForgetPolicy | None = None):
        self.policy = policy or ForgetPolicy()

    def sweep(
        self,
        *,
        store: MemoryStore,
        link_index: dict[str, list[str]] | None = None,
        derived_stores: list[MemoryStore] | None = None,
    ) -> list[str]:
        """Sweep one store; return the list of keys that were forgotten.

        `link_index` maps an episodic key to a list of derived keys (the
        derived memories that referenced it). When a key is forgotten, its
        derived memories are also forgotten (SSGM propagation).
        """
        now_ns = time.time_ns()
        to_forget: list[str] = []
        for item in store.all_active():
            score = self._retention_score(item, now_ns)
            if score < self.policy.threshold:
                to_forget.append(item.key)

        for key in to_forget:
            store.forget(key, policy_id=self.policy.policy_id)
            if link_index and derived_stores:
                self._propagate(key, link_index, derived_stores)

        return to_forget

    def _retention_score(self, item: MemoryItem, now_ns: int) -> float:
        age_ns = max(0, now_ns - item.valid_from_ns)
        recency_factor = math.exp(-self.policy.recency_lambda * age_ns)
        return item.importance * recency_factor

    def _propagate(
        self,
        forgotten_key: str,
        link_index: dict[str, list[str]],
        derived_stores: list[MemoryStore],
    ) -> None:
        for derived_key in link_index.get(forgotten_key, []):
            for store in derived_stores:
                if derived_key in store:
                    store.forget(
                        derived_key,
                        policy_id=f"{self.policy.policy_id}.propagated",
                    )
                    break
