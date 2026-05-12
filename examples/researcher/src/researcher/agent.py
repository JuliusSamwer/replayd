"""The researcher agent loop.

Given a research question, the agent:
  1. RETRIEVE from semantic + episodic memory (multi-signal scoring).
  2. If retrieval shows an evidence gap, invoke REFLECT to consolidate
     what we have, then SEARCH the knowledge base.
  3. WRITE search hits to episodic, with importance from the KB hint.
  4. RETRIEVE again, now augmented.
  5. REFLECT if triggered (gap OR contradiction).
  6. FORGET low-importance episodic memories (sweep).
  7. Compose an answer via the LLM, conditioned on the retrieved set.

Every step produces MemoryOps via the active Replayd session. The agent
itself emits nothing custom — all state changes go through the spec.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .llm import Llm
from .memory import (
    Embedder,
    Forgetter,
    MemoryStore,
    Reflector,
    ReflectTrigger,
    Retriever,
)
from .memory.reflector import ReflectionInput, ReflectionOutput, SummarizerFn
from .memory.stores import MemoryItem
from .tools import KbDocument, MockSearchTool


@dataclass
class AgentConfig:
    top_k_retrieve: int = 5
    forget_every_n_steps: int = 5
    reflection_trigger_on_evidence_gap: bool = True
    system_prompt: str = (
        "You are a careful research assistant. Answer using only the provided "
        "memories. If they are insufficient, say so. Be specific."
    )


@dataclass
class AgentTraceRecord:
    """In-memory record of what happened during one run. Useful for the demo's
    summary printout. The authoritative record is the captured Replayd trace.
    """

    question: str
    retrievals: list[int] = field(default_factory=list)  # hit counts
    searches: int = 0
    writes: int = 0
    reflections: list[str] = field(default_factory=list)  # trigger reasons
    forgets: int = 0
    final_answer: str = ""


class ResearcherAgent:
    """The reference agent.

    Construct once per session. Call `.research(question)` to do one
    end-to-end run that captures a trace via the active Replayd session.
    """

    def __init__(
        self,
        *,
        llm: Llm,
        embedder: Embedder,
        retriever: Retriever,
        reflector: Reflector,
        forgetter: Forgetter,
        episodic: MemoryStore,
        semantic: MemoryStore,
        search_tool: MockSearchTool | None = None,
        config: AgentConfig | None = None,
    ):
        self.llm = llm
        self.embedder = embedder
        self.retriever = retriever
        self.reflector = reflector
        self.forgetter = forgetter
        self.episodic = episodic
        self.semantic = semantic
        self.search_tool = search_tool or MockSearchTool()
        self.config = config or AgentConfig()
        self._step = 0

    # ----- public entry point -----

    def research(self, question: str) -> AgentTraceRecord:
        record = AgentTraceRecord(question=question)

        # Step 1: initial retrieval.
        initial_hits = self.retriever.retrieve(
            query=question,
            stores=[self.semantic, self.episodic],
            top_k=self.config.top_k_retrieve,
        )
        record.retrievals.append(len(initial_hits))

        # Step 2: evidence-gap check → reflect on what we have, then search.
        if self.config.reflection_trigger_on_evidence_gap and Retriever.evidence_gap_signal(
            initial_hits
        ):
            if initial_hits:
                self._reflect(
                    sources=[h.item for h in initial_hits],
                    trigger=ReflectTrigger.EVIDENCE_GAP,
                    note="initial retrieval thin; consolidating before search",
                )
                record.reflections.append(ReflectTrigger.EVIDENCE_GAP.value)
            record.searches += 1
            docs = self.search_tool(question, k=4)
            for doc in docs:
                self._ingest_doc(doc)
                record.writes += 1

        # Step 3: re-retrieve with the augmented memory.
        augmented_hits = self.retriever.retrieve(
            query=question,
            stores=[self.semantic, self.episodic],
            top_k=self.config.top_k_retrieve,
        )
        record.retrievals.append(len(augmented_hits))

        # Step 4: scheduled reflection over the newly-written episodes.
        if record.writes >= 3:
            top_episodic = sorted(
                self.episodic.all_active(), key=lambda i: i.importance, reverse=True
            )[:5]
            if top_episodic:
                self._reflect(
                    sources=top_episodic,
                    trigger=ReflectTrigger.SCHEDULED,
                    note="post-search consolidation",
                )
                record.reflections.append(ReflectTrigger.SCHEDULED.value)

        # Step 5: forgetting sweep.
        forgotten = self.forgetter.sweep(store=self.episodic)
        record.forgets = len(forgotten)

        # Step 6: compose the final answer.
        final_hits = self.retriever.retrieve(
            query=question,
            stores=[self.semantic, self.episodic],
            top_k=self.config.top_k_retrieve,
        )
        record.retrievals.append(len(final_hits))
        record.final_answer = self._compose_answer(question, [h.item.text for h in final_hits])
        return record

    # ----- internal -----

    def _ingest_doc(self, doc: KbDocument) -> None:
        text = f"[{doc.doc_id}] {doc.title} — {doc.snippet}"
        emb = self.embedder([text])[0]
        self.episodic.write(
            text=text, embedding=emb, importance=doc.importance_hint, doc_id=doc.doc_id
        )

    def _reflect(self, *, sources: list[MemoryItem], trigger: ReflectTrigger, note: str) -> None:
        summarizer: SummarizerFn = self._llm_summarizer
        self.reflector.reflect(
            sources=sources,
            trigger=trigger,
            target_store=self.semantic,
            summarizer=summarizer,
            note=note,
        )

    def _llm_summarizer(self, inp: ReflectionInput) -> ReflectionOutput:
        """LLM-backed summarizer. Asks the model to consolidate the source
        memories into a single semantic claim. Importance is heuristic."""
        bullets = "\n".join(f"- {s.text}" for s in inp.sources)
        prompt = (
            f"Synthesize the following research notes into ONE concise claim "
            f"(<=40 words). Focus on what they collectively imply.\n\n"
            f"Notes:\n{bullets}\n\nConcise claim:"
        )
        summary = self.llm.generate(prompt, system=self.config.system_prompt).strip()
        # Bound importance by the max source importance, slightly elevated.
        max_src_imp = max((s.importance for s in inp.sources), default=0.5)
        return ReflectionOutput(summary_text=summary, importance=min(0.95, max_src_imp + 0.05))

    def _compose_answer(self, question: str, memories: list[str]) -> str:
        context = "\n".join(f"- {m}" for m in memories)
        prompt = (
            f"Question: {question}\n\n"
            f"Relevant memories:\n{context}\n\n"
            f"Answer the question concisely (2-4 sentences), "
            f"citing memories by their bracketed doc_id where applicable."
        )
        return self.llm.generate(prompt, system=self.config.system_prompt).strip()
