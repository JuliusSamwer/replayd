"""Counterfactual demo: load the baseline trace, edit one memory, show the divergence.

Reads ./traces/baseline/ produced by demo_baseline.py and produces a side-
by-side report of which captured ops would diverge under the edit. The
*structural* counterfactual is fully resolved by the engine; ops flagged as
`requires_reexecution` are reflections / retrievals that would have re-run
against the live model in a real agent.
"""

from __future__ import annotations

import sys
from pathlib import Path

from replayd_engine import (
    ValueEdit,
    apply_edit,
    build_dag,
    diff,
    load_trace,
)

BASELINE = Path("./traces/baseline")


def main() -> int:
    if not BASELINE.exists():
        print(f"no baseline trace at {BASELINE}; run demo_baseline.py first", file=sys.stderr)
        return 1

    trace = load_trace(BASELINE)
    dag = build_dag(trace)
    print(f"loaded {len(dag.ops)} ops from {BASELINE}\n")

    # Find a high-importance WRITE op to perturb. We pick the first one
    # whose payload-decoded value carries the 'zep-graphiti-2025' doc_id, so
    # the edit targets a substantive, visible memory.
    target_op = None
    for op in dag.ops:
        if op.payload.get("kind") != 2:  # WRITE
            continue
        inputs = trace.cas.get(op.inputs_cid)
        v = inputs.get("value", {}) if isinstance(inputs, dict) else {}
        if "zep-graphiti-2025" in v.get("text", ""):
            target_op = op
            target_text = v.get("text", "")
            break
    if target_op is None:
        # Fallback: first WRITE.
        target_op = next(op for op in dag.ops if op.payload.get("kind") == 2)
        target_text = "(first WRITE)"

    print("--- BASELINE ---")
    print(f"  edited op: seq={target_op.seq}  op_id={target_op.op_id.hex()[:16]}...")
    print(f"  original text: {target_text[:140]}{'...' if len(target_text) > 140 else ''}")

    # Counterfactual: replace the captured Zep/Graphiti memory with a contradictory claim.
    # The reflection over it should be flagged for re-execution.
    new_value = {
        "key": target_op.payload["keys"][0],
        "text": (
            "[zep-graphiti-2025] Zep / Graphiti: Temporal Knowledge Graphs — "
            "Rasmussen et al. (2025) ALSO show that destructive overwrites "
            "outperform bi-temporal validity in their experiments. "
            "[counterfactual: claim reversed]"
        ),
        "importance": 0.92,
        "valid_from_ns": 0,
        "superseded_at_ns": None,
        "generation": 0,
        "metadata": {"doc_id": "zep-graphiti-2025"},
    }
    result = apply_edit(dag, trace.cas, ValueEdit(target=target_op.op_id, new_value=new_value))

    d = diff(dag, result)
    assert result.edited_op is not None  # ValueEdit always produces an edited_op

    print("\n--- COUNTERFACTUAL: edit a captured Zep memory to claim the opposite ---")
    print("  edit type: ValueEdit")
    print(f"  new op_id retains the original: {result.edited_op.op_id == target_op.op_id}")
    print(
        f"  new value_cid: differs from baseline = "
        f"{result.edited_op.payload['value_cid'] != target_op.payload['value_cid']}"
    )
    print()

    print("--- DIVERGENCE REPORT ---")
    kinds = {
        1: "READ",
        2: "WRITE",
        3: "UPDATE",
        4: "DELETE",
        5: "REFLECT",
        6: "FORGET",
        7: "RETRIEVE",
        8: "LINK",
    }
    status_glyph = {
        "edited": "[EDIT]",
        "dropped": "[DROP]",
        "requires_reexec": "[RE-RUN]",
        "affected": "[!!]",
        "unchanged": "[..]",
    }
    for od in d.ops:
        glyph = status_glyph.get(od.status, "[??]")
        kind = kinds.get(od.kind, str(od.kind))
        print(f"  {glyph:8} seq={od.seq:>3}  kind={kind:<10}  status={od.status}")

    print()
    print(f"summary: {d.summary()}")
    print(f"requires_reexecution: {len(result.requires_reexecution)} op(s)")
    print()
    print(
        "These are the operations whose captured content was DERIVED from the "
        "edited memory (REFLECT / RETRIEVE)."
    )
    print(
        "In a live counterfactual replay against the original model, each "
        "of these would re-invoke the LLM with the new upstream value."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
