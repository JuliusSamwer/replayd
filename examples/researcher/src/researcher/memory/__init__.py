"""Memory architecture.

stores      — three CoALA stores (working / episodic / semantic) with
              Zep-style temporal bi-validity on episodic + semantic.
retriever   — Generative-Agents multi-signal scoring with one-hop
              LINK-graph expansion.
reflector   — MemR3-style REFLECT-as-action: triggered by evidence-gap
              or contradiction signals, not a fixed cadence.
forgetter   — SSGM-inspired layered tombstoning.
embed       — embedding shim. Defaults to fastembed (CPU, small);
              replaceable with any callable that returns vectors.
"""

from .embed import Embedder, FastEmbedEmbedder
from .forgetter import Forgetter
from .reflector import Reflector, ReflectTrigger
from .retriever import RetrievedHit, Retriever
from .stores import MemoryItem, MemoryStore

__all__ = [
    "Embedder",
    "FastEmbedEmbedder",
    "Forgetter",
    "MemoryItem",
    "MemoryStore",
    "ReflectTrigger",
    "Reflector",
    "RetrievedHit",
    "Retriever",
]
