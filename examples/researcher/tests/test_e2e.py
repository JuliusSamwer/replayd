"""End-to-end correctness test for the researcher demo.

Captures a trace via the agent, runs it through the engine, verifies:
  - integrity passes
  - verbatim replay passes
  - a counterfactual edit on a captured WRITE correctly flags the
    downstream REFLECT as requires_reexecution

This is the launch-demo regression test. If it breaks, the demo breaks.
"""

from __future__ import annotations

from pathlib import Path

from replayd import EnvRecord, ModelIdentity, SamplerConfig, trace
from replayd_engine import (
    ValueEdit,
    apply_edit,
    build_dag,
    load_trace,
    replay_verbatim,
    verify_integrity,
)

from researcher.agent import ResearcherAgent
from researcher.llm import MockLlm
from researcher.memory import Forgetter, MemoryStore, Reflector, Retriever
from researcher.memory.embed import HashingEmbedder


def _run_demo(root: Path) -> int:
    """Run the researcher agent end-to-end, return the captured op count."""

    def route(prompt: str, _system: str | None) -> str:
        if "Synthesize" in prompt:
            return "Synthesized claim about memory."
        return "Mock answer."

    llm = MockLlm(route=route)
    embedder = HashingEmbedder(dim=64)
    env = EnvRecord(
        replayd_version="0.0.0",
        model=ModelIdentity(provider="mock", model_id=llm.model_id, model_version="t"),
        sampler=SamplerConfig(temperature=0.0),
    )

    with trace.session(agent_id="researcher", root=root, env=env):
        agent = ResearcherAgent(
            llm=llm,
            embedder=embedder,
            retriever=Retriever(embedder=embedder),
            reflector=Reflector(embedder=embedder),
            forgetter=Forgetter(),
            episodic=MemoryStore("episodic", embed_dim=embedder.dim),
            semantic=MemoryStore("semantic", embed_dim=embedder.dim),
        )
        rec = agent.research(
            "What are the main ideas in modern agent memory and how do they compare?"
        )

    assert rec.writes >= 3
    assert len(rec.reflections) >= 1
    return len(rec.reflections)


def test_capture_integrity_and_verbatim(tmp_path: Path) -> None:
    _run_demo(tmp_path)

    loaded = load_trace(tmp_path)
    dag = build_dag(loaded)
    assert len(dag.ops) >= 8

    integrity = verify_integrity(dag, loaded.cas)
    assert integrity.ok, [str(i) for i in integrity.issues[:3]]

    result = replay_verbatim(dag, loaded.cas)
    assert result.ok, [d.detail for d in result.divergences[:3]]
    # All MemoryOps replay clean. Reflections downgrade to ADVISORY and are
    # counted there. Some LINK ops default to VERBATIM.
    assert result.ops_replayed_verbatim > 0


def test_counterfactual_on_captured_write_flags_reflect(tmp_path: Path) -> None:
    _run_demo(tmp_path)

    loaded = load_trace(tmp_path)
    dag = build_dag(loaded)

    # Edit the first WRITE op. The reflection downstream should be flagged.
    write_op = next(o for o in dag.ops if o.payload.get("kind") == 2)
    result = apply_edit(
        dag,
        loaded.cas,
        ValueEdit(
            target=write_op.op_id,
            new_value={
                "key": write_op.payload["keys"][0],
                "text": "counterfactual: nothing of substance",
                "importance": 0.5,
                "valid_from_ns": 0,
                "superseded_at_ns": None,
                "generation": 0,
                "metadata": {},
            },
        ),
    )
    assert result.edited_op is not None
    # The agent emits at least one REFLECT op whose causal_deps include the
    # WRITE ops that fed it. The counterfactual must flag that REFLECT.
    reflect_ops = [o for o in dag.ops if o.payload.get("kind") == 5]
    assert reflect_ops, "agent should produce at least one REFLECT op"
    affected_reflects = [r for r in reflect_ops if r.op_id in result.requires_reexecution]
    assert affected_reflects, (
        "expected at least one REFLECT to require re-execution after editing "
        "a source WRITE; got none. causal_deps wiring may be broken."
    )
