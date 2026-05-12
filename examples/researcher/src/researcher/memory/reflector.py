"""Reflection-as-action (MemR3-style).

REFLECT is not a fixed cadence cron. The agent invokes it as a deliberate
action, with explicit trigger reasons. Two triggers in v0:

  - EVIDENCE_GAP    — the retriever returned weak/no relevant hits for a
                      query the agent considers important.
  - CONTRADICTION   — a newly written fact conflicts with an existing
                      semantic memory. Triggers reflection that may
                      supersede the older memory (Zep-style).

Reflection consumes selected episodic memories and produces:
  1. One or more semantic memories (consolidation).
  2. One or more LINK ops connecting the consolidations to their sources.

The reflector takes a `summarize` callable that the agent supplies. In v0,
the agent passes an LLM-backed summarizer; tests can pass a deterministic
stub.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from replayd import Determinism, memory_op

from .embed import Embedder
from .stores import MemoryItem, MemoryStore


class ReflectTrigger(Enum):
    EVIDENCE_GAP = "evidence_gap"
    CONTRADICTION = "contradiction"
    SCHEDULED = "scheduled"  # explicit user-driven; less common


@dataclass
class ReflectionInput:
    sources: list[MemoryItem]
    trigger: ReflectTrigger
    note: str = ""


@dataclass
class ReflectionOutput:
    summary_text: str
    importance: float = 0.7  # consolidations are more important than raw episodes
    superseded_keys: list[str] | None = None  # set when this contradicts existing semantics


# Type alias for the LLM-backed summarizer the agent supplies.
SummarizerFn = Callable[[ReflectionInput], ReflectionOutput]


class Reflector:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def reflect(
        self,
        *,
        sources: list[MemoryItem],
        trigger: ReflectTrigger,
        target_store: MemoryStore,
        summarizer: SummarizerFn,
        note: str = "",
    ) -> MemoryItem:
        """Run a single reflection. Captures one REFLECT op + per-source LINK ops.

        Returns the new semantic memory.
        """
        # 1) Invoke the supplied summarizer. The agent owns determinism here;
        #    if the summarizer is an LLM call, the REFLECT op should be
        #    captured with determinism=ADVISORY.
        reflect_input = ReflectionInput(sources=sources, trigger=trigger, note=note)
        out = summarizer(reflect_input)

        # 2) Materialize the new semantic memory. We mirror MemoryStore.write
        #    behavior but capture REFLECT (not WRITE) because the value was
        #    derived from upstream memory ops — that's what makes counterfactual
        #    replay over reflections meaningful.
        embedding = self.embedder([out.summary_text])[0]
        import uuid

        new_key = f"{target_store.name}:{uuid.uuid4().hex[:12]}"
        new_item = MemoryItem(
            key=new_key,
            text=out.summary_text,
            embedding=list(embedding),
            importance=out.importance,
            metadata={"derived_via": "reflection", "trigger": trigger.value, "note": note},
        )
        # Direct-poke the store internals: we intentionally do NOT route this
        # through MemoryStore.write because we need to emit a REFLECT op (not
        # WRITE) with causal_deps pointing at the source memories' ops. The
        # store contract is satisfied: state is consistent post-op.
        target_store._active[new_key] = new_item
        target_store._history[new_key] = [new_item]

        # 3) The REFLECT op's causal_deps must point at the producing op_ids of
        #    each source memory so the replay engine's counterfactual logic
        #    can identify this reflection as `requires_reexecution` when any
        #    source is edited. Sources without a producing_op_id are ignored
        #    (this happens only in tests that bypass the store).
        causal_deps = [s.producing_op_id for s in sources if s.producing_op_id is not None]

        reflect_op = memory_op.reflect(
            store=target_store.name,
            keys=[new_key],
            value=new_item.to_dict(),
            policy_id=f"researcher.reflector@{trigger.value}",
            causal_deps=causal_deps,
            determinism=Determinism.ADVISORY,
            attributes={
                "replayd.researcher.trigger": trigger.value,
                "replayd.researcher.source_count": len(sources),
                "replayd.researcher.note": note,
            },
        )
        new_item.producing_op_id = reflect_op.op_id

        # 4) Per-source LINK ops (typed: "derived_from") so the agent can
        #    walk back from a reflection to its sources at retrieval time.
        for src in sources:
            memory_op.link(
                store=target_store.name,
                from_keys=[new_key],
                to_keys=[src.key],
                link_type="derived_from",
            )

        # 5) If the reflection supersedes existing semantic memories (Zep
        #    pattern), emit superseded_by links + tombstone the prior ones.
        if out.superseded_keys:
            for old_key in out.superseded_keys:
                if old_key in target_store:
                    memory_op.link(
                        store=target_store.name,
                        from_keys=[new_key],
                        to_keys=[old_key],
                        link_type="supersedes",
                    )
                    # Tombstone the old; the new is the current truth.
                    target_store.forget(old_key, policy_id="reflector.superseded")

        return new_item


# A simple deterministic summarizer for tests + offline demos.
def make_concat_summarizer(prefix: str = "consolidation") -> SummarizerFn:
    def summarize(inp: ReflectionInput) -> ReflectionOutput:
        bullets = " | ".join(s.text for s in inp.sources)
        return ReflectionOutput(
            summary_text=f"{prefix}({inp.trigger.value}): {bullets}",
            importance=0.7,
        )

    return summarize
