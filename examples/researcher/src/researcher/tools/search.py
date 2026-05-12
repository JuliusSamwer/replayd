"""Mock knowledge-base search.

The demo's KB is a small hand-curated set of documents about agent memory
architecture (so the demo question is on-topic when the agent self-narrates).
A real search backend (Tavily, Brave, etc.) would slot in via a single
interface: `__call__(query, k) -> list[KbDocument]`.

Marked `pure` for Replayd's tool-purity semantics, since results are a
deterministic function of (query, kb). The mock is genuinely pure.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KbDocument:
    doc_id: str
    title: str
    snippet: str
    importance_hint: float  # KB author's hint at importance, [0, 1]


_DEFAULT_KB: list[KbDocument] = [
    KbDocument(
        doc_id="coala-2024",
        title="Cognitive Architectures for Language Agents (CoALA)",
        snippet=(
            "Sumers and Yao propose a unified taxonomy for LLM agents with four "
            "memory types: working, episodic, semantic, and procedural. The "
            "taxonomy frames the design space for memory-rich agents."
        ),
        importance_hint=0.9,
    ),
    KbDocument(
        doc_id="generative-agents-2023",
        title="Generative Agents: Interactive Simulacra of Human Behavior",
        snippet=(
            "Park et al. introduce a memory stream architecture with retrieval "
            "based on three weighted signals: recency, importance, and relevance. "
            "Reflection passes generate higher-level insights from memories."
        ),
        importance_hint=0.85,
    ),
    KbDocument(
        doc_id="zep-graphiti-2025",
        title="Zep / Graphiti: Temporal Knowledge Graphs for Agent Memory",
        snippet=(
            "Rasmussen et al. (arXiv:2501.13956, Jan 2025) propose a bi-temporal "
            "memory model where every fact has a valid_from and a superseded_at "
            "timestamp. Updates never destructively overwrite; old facts get "
            "tombstoned and linked. Outperforms MemGPT on DMR by ~1.4 points "
            "with substantially lower latency."
        ),
        importance_hint=0.92,
    ),
    KbDocument(
        doc_id="memgpt-2023",
        title="MemGPT / Letta: Towards LLMs as Operating Systems",
        snippet=(
            "Packer et al. introduce a two-tier memory: in-context core memory "
            "that the agent can self-edit, and out-of-context archival memory "
            "with retrieval. The agent decides when to move data between tiers."
        ),
        importance_hint=0.8,
    ),
    KbDocument(
        doc_id="a-mem-2024",
        title="A-MEM: Agentic Memory for LLM Agents",
        snippet=(
            "Xu et al. propose typed links between memory items as a "
            "Zettelkasten-style structure. Reflection passes generate links "
            "(elaborates, contradicts, temporally_follows) and retrieval can "
            "expand through them."
        ),
        importance_hint=0.78,
    ),
    KbDocument(
        doc_id="hipporag-2024",
        title="HippoRAG: Neurobiologically Inspired Long-Term Memory for LLMs",
        snippet=(
            "Gutierrez et al. (NeurIPS 2024) use personalized PageRank over a "
            "knowledge graph to do single-step multi-hop retrieval. Beats "
            "standard RAG on multi-hop benchmarks by a wide margin."
        ),
        importance_hint=0.82,
    ),
    KbDocument(
        doc_id="memr3-2025",
        title="MemR3: Reflection-as-Action for Long-Lived Agents",
        snippet=(
            "Recent work (arXiv:2512.20237, Dec 2025) makes REFLECT a first-class "
            "control action invoked by the agent on evidence-gap or contradiction "
            "signals, rather than a fixed cadence."
        ),
        importance_hint=0.7,
    ),
    KbDocument(
        doc_id="em-llm-hierarchical-2025",
        title="Hierarchical Episodic Memory (ICLR 2025)",
        snippet=(
            "Direct successor to EM-LLM. Event boundaries are detected at "
            "multiple temporal scales: fine-grained via token surprise, coarse "
            "via cosine clustering of event summaries."
        ),
        importance_hint=0.75,
    ),
    KbDocument(
        doc_id="mem0-2025",
        title="Mem0: Memory for AI Agents",
        snippet=(
            "Chhikara et al. (ECAI 2025) provide the most comprehensive head-to-"
            "head comparison of memory systems on the LoCoMo benchmark. The two-"
            "tier extract-then-update pipeline performs well on open-domain QA."
        ),
        importance_hint=0.8,
    ),
    KbDocument(
        doc_id="ssgm-2026",
        title="Layered Forgetting for Verifiable Memory Deletion",
        snippet=(
            "SSGM (arXiv:2603.11768) shows that naive single-layer forgetting "
            "achieves only 18% deletion robustness. A seven-layer propagation "
            "through raw / embeddings / summaries / entities / tool transcripts "
            "/ neighborhoods / context achieves 94%."
        ),
        importance_hint=0.65,
    ),
]


class MockSearchTool:
    """Deterministic mock search.

    Tool purity: `pure` for Replayd's purposes. Same query against the same
    KB yields the same result, byte-for-byte.
    """

    purity = "pure"

    def __init__(self, kb: list[KbDocument] | None = None):
        self.kb = kb if kb is not None else list(_DEFAULT_KB)

    def __call__(self, query: str, k: int = 3) -> list[KbDocument]:
        # Simple lexical scoring on lowercased token overlap. Deterministic.
        query_tokens = {t for t in query.lower().split() if len(t) > 2}
        scored: list[tuple[float, KbDocument]] = []
        for doc in self.kb:
            text = f"{doc.title} {doc.snippet}".lower()
            tokens = set(text.split())
            overlap = len(query_tokens & tokens)
            if overlap > 0:
                scored.append((overlap + doc.importance_hint, doc))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [doc for _, doc in scored[:k]]
