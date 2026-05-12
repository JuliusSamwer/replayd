"""Shared test fixtures: builders that capture a real trace via the SDK,
which gives the engine tests something to chew on without hand-rolling
Parquet."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import replayd
from replayd import memory_op, trace


@pytest.fixture
def small_trace(tmp_path: Path) -> Path:
    """A small trace covering WRITE / UPDATE / DELETE / RETRIEVE."""
    with trace.session(agent_id="t", root=tmp_path):
        memory_op.write(store="episodic", keys=["a"], value={"n": 1})
        memory_op.write(store="episodic", keys=["b"], value={"n": 2})
        memory_op.update(store="episodic", keys=["a"], value={"n": 11}, prior_value={"n": 1})
        memory_op.delete(store="episodic", keys=["b"], prior_value={"n": 2})
        memory_op.retrieve(
            store="episodic",
            query="n",
            top_k_requested=1,
            hits=[("a", {"n": 11}, 0.95)],
        )
    return tmp_path


@pytest.fixture
def make_trace() -> Callable[[Path, int], None]:
    """Return a builder that captures a trace with N WRITE ops at the given root.

    Used by the 10k-op fixture gate. Caller passes the tmp directory and op count.
    """

    def _build(root: Path, n_ops: int) -> None:
        with trace.session(agent_id="bench", root=root):
            for i in range(n_ops):
                memory_op.write(
                    store="episodic",
                    keys=[f"k{i}"],
                    value={"i": i, "tag": f"v{i % 10}"},
                )

    return _build


# Re-export so test files can `from conftest import small_trace`
__all__ = ["make_trace", "replayd", "small_trace"]
