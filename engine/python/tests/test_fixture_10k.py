"""The week-3 CI gate from the roadmap:

    "10k-op fixture replays clean"

Captures a 10,000-op synthetic trace via the SDK, then runs the full engine
pipeline (load → dag → integrity → verbatim) and asserts it passes. If this
test fails, the spec/SDK/engine are not yet self-consistent and v0 cannot ship.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from replayd_engine import build_dag, load_trace, replay_verbatim, verify_integrity


def test_10k_op_fixture_replays_clean(
    tmp_path: Path,
    make_trace: Callable[[Path, int], None],
) -> None:
    n = 10_000
    t0 = time.perf_counter()
    make_trace(tmp_path, n)
    capture_s = time.perf_counter() - t0

    t1 = time.perf_counter()
    trace = load_trace(tmp_path)
    load_s = time.perf_counter() - t1

    assert len(trace.ops) == n

    t2 = time.perf_counter()
    dag = build_dag(trace)
    dag_s = time.perf_counter() - t2

    t3 = time.perf_counter()
    integrity = verify_integrity(dag, trace.cas)
    integ_s = time.perf_counter() - t3
    assert integrity.ok, [str(i) for i in integrity.issues[:5]]

    t4 = time.perf_counter()
    result = replay_verbatim(dag, trace.cas)
    replay_s = time.perf_counter() - t4
    assert result.ok, [d.detail for d in result.divergences[:5]]
    assert result.ops_replayed_verbatim == n

    print(
        f"\n10k fixture: capture={capture_s:.2f}s  load={load_s:.2f}s  "
        f"dag={dag_s:.2f}s  integrity={integ_s:.2f}s  replay={replay_s:.2f}s"
    )
