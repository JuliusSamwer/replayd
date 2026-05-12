"""Baseline demo: capture a research-assistant trace end-to-end.

Two modes, selected by env var:

  REPLAYD_DEMO_BACKEND=mock   (default; deterministic, no model needed)
  REPLAYD_DEMO_BACKEND=ollama (real Qwen2.5-7B via Ollama)

Writes the trace to ./traces/baseline/. The counterfactual demo expects it
there.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from replayd import EnvRecord, ModelIdentity, SamplerConfig, trace

from researcher.agent import ResearcherAgent
from researcher.llm import Llm, MockLlm, OllamaLlm
from researcher.memory import (
    FastEmbedEmbedder,
    Forgetter,
    MemoryStore,
    Reflector,
    Retriever,
)
from researcher.memory.embed import Embedder, HashingEmbedder

QUESTION = (
    "What are the main architectural ideas behind modern agent memory systems, "
    "and how do they compare to each other?"
)


def make_llm() -> Llm:
    backend = os.environ.get("REPLAYD_DEMO_BACKEND", "mock").lower()
    if backend == "ollama":
        return OllamaLlm()

    # Deterministic mock: small set of canned synthesis responses.
    def route(prompt: str, _system: str | None) -> str | None:
        if "Synthesize the following research notes" in prompt:
            if "CoALA" in prompt and "Generative Agents" in prompt:
                return (
                    "Agent-memory systems organize storage into working / episodic "
                    "/ semantic stores and retrieve via weighted recency, importance, "
                    "and relevance signals."
                )
            if "Zep" in prompt or "temporal" in prompt.lower():
                return (
                    "Zep / Graphiti add bi-temporal validity, so updates never destroy "
                    "prior knowledge — the prior version is superseded and linked."
                )
            return (
                "These sources converge on the view that agent memory needs "
                "explicit, structured, retrievable state."
            )
        if "Answer the question concisely" in prompt:
            return (
                "Modern agent memory blends a three-store taxonomy (CoALA: working, "
                "episodic, semantic), multi-signal retrieval (Generative Agents: "
                "recency + importance + relevance), and 2025-era temporal bi-validity "
                "(Zep / Graphiti: every fact has valid_from / superseded_at). Newer "
                "work (MemR3, hierarchical episodic memory at ICLR 2025) makes "
                "REFLECT a deliberate control action triggered by evidence gaps."
            )
        return None

    return MockLlm(route=route)


def make_embedder() -> Embedder:
    if os.environ.get("REPLAYD_DEMO_EMBEDDER", "hashing") == "fastembed":
        return FastEmbedEmbedder()
    return HashingEmbedder(dim=128)


def main() -> int:
    out_dir = Path("./traces/baseline")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    llm = make_llm()
    embedder = make_embedder()
    env = EnvRecord(
        replayd_version="0.0.0",
        model=ModelIdentity(
            provider="ollama" if isinstance(llm, OllamaLlm) else "mock",
            model_id=llm.model_id,
            model_version="local",
            supports_seeded_sampling=False,
        ),
        sampler=SamplerConfig(temperature=0.0),
    )

    with trace.session(agent_id="researcher", root=out_dir, env=env):
        agent = ResearcherAgent(
            llm=llm,
            embedder=embedder,
            retriever=Retriever(embedder=embedder),
            reflector=Reflector(embedder=embedder),
            forgetter=Forgetter(),
            episodic=MemoryStore("episodic", embed_dim=embedder.dim),
            semantic=MemoryStore("semantic", embed_dim=embedder.dim),
        )
        record = agent.research(QUESTION)

    print(f"trace captured at: {out_dir.resolve()}")
    print(f"  question:    {record.question}")
    print(f"  retrievals:  {record.retrievals}")
    print(f"  searches:    {record.searches}")
    print(f"  writes:      {record.writes}")
    print(f"  reflections: {record.reflections}")
    print(f"  forgets:     {record.forgets}")
    print()
    print(f"agent's answer:\n{record.final_answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
