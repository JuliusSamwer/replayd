"""Multi-signal retrieval with one-hop LINK-graph expansion.

Default scoring follows Generative Agents (Park et al., UIST 2023):

    score(memory, query) = alpha * recency
                         + beta  * importance
                         + gamma * relevance

where:
  - recency   = exp(-lambda * age_seconds)  (decays toward 0 over time)
  - importance is the per-memory score in [0, 1] (assigned at write time)
  - relevance is cosine similarity between memory and query embeddings

After scoring, we do a one-hop expansion through the LINK graph (HippoRAG /
EcphoryRAG inspired): for each top-k hit, follow its outbound links and
re-score the linked memories, then re-rank the union.

Captures one RETRIEVE MemoryOp per call.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from replayd import QueryKind, memory_op

from .embed import Embedder
from .stores import MemoryItem, MemoryStore


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


@dataclass
class RetrievedHit:
    item: MemoryItem
    score: float
    components: dict[str, float]  # {"recency": .., "importance": .., "relevance": ..}


class Retriever:
    def __init__(
        self,
        embedder: Embedder,
        *,
        alpha: float = 0.3,  # recency weight
        beta: float = 0.3,  # importance weight
        gamma: float = 0.4,  # relevance weight
        decay_lambda: float = 1e-9,  # 1 / (~30 days in ns) — tunable
    ):
        self.embedder = embedder
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.decay_lambda = decay_lambda

    def retrieve(
        self,
        *,
        query: str,
        stores: list[MemoryStore],
        top_k: int = 5,
        graph_links: dict[str, list[str]] | None = None,
    ) -> list[RetrievedHit]:
        """Retrieve across the given stores. Captures one RETRIEVE op.

        `graph_links` (optional): map of key -> list of linked keys. If
        provided, we do a one-hop expansion and re-rank the union.
        """
        query_vec = self.embedder([query])[0]
        now_ns = time.time_ns()
        candidates: list[RetrievedHit] = []
        for store in stores:
            for item in store.all_active():
                hit = self._score(item, query_vec, now_ns)
                candidates.append(hit)
        candidates.sort(key=lambda h: h.score, reverse=True)
        base = candidates[: max(top_k * 2, top_k)]

        # Graph expansion: pull in neighbors of top hits, rescore the union.
        if graph_links:
            seen_keys = {h.item.key for h in base}
            additions: list[RetrievedHit] = []
            for hit in candidates[:top_k]:
                for neighbor_key in graph_links.get(hit.item.key, []):
                    if neighbor_key in seen_keys:
                        continue
                    for store in stores:
                        if neighbor_key in store:
                            additions.append(
                                self._score(store.get(neighbor_key), query_vec, now_ns)
                            )
                            seen_keys.add(neighbor_key)
                            break
            candidates = base + additions
            candidates.sort(key=lambda h: h.score, reverse=True)

        top = candidates[:top_k]
        # Capture as a RETRIEVE MemoryOp. The op's hit_cids + scores let a
        # counterfactual edit the retrieval result (ScoresEdit or
        # RetrieveHitsEdit) and replay downstream.
        hits_payload = [(h.item.key, h.item.to_dict(), h.score) for h in top]
        memory_op.retrieve(
            store=stores[0].name if len(stores) == 1 else "+".join(s.name for s in stores),
            query=query,
            top_k_requested=top_k,
            hits=hits_payload,
            query_kind=QueryKind.TEXT,
            attributes={
                "replayd.researcher.scoring.alpha": self.alpha,
                "replayd.researcher.scoring.beta": self.beta,
                "replayd.researcher.scoring.gamma": self.gamma,
            },
        )
        return top

    # ----- internal -----

    def _score(self, item: MemoryItem, query_vec: list[float], now_ns: int) -> RetrievedHit:
        age_ns = max(0, now_ns - item.valid_from_ns)
        recency = math.exp(-self.decay_lambda * age_ns)
        importance = item.importance
        relevance = _cosine(item.embedding, query_vec)
        score = self.alpha * recency + self.beta * importance + self.gamma * relevance
        return RetrievedHit(
            item=item,
            score=score,
            components={
                "recency": recency,
                "importance": importance,
                "relevance": relevance,
            },
        )

    @staticmethod
    def evidence_gap_signal(hits: list[RetrievedHit], threshold: float = 0.35) -> bool:
        """MemR3-style evidence-gap detection.

        Returns True if the top retrieved hit's relevance is below threshold
        (i.e., we have no good evidence for the query) — a trigger for the
        agent to invoke REFLECT or to search more aggressively.
        """
        if not hits:
            return True
        return hits[0].components["relevance"] < threshold


