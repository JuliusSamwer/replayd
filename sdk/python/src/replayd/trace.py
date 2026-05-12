"""Public trace API.

Typical usage:

    from replayd import trace, memory_op
    from replayd.env import EnvRecord

    env = EnvRecord(replayd_version=replayd.__version__)
    with trace.session(agent_id="my-agent", root="./traces", env=env):
        memory_op.write(store="episodic", keys=["k1"], value={"...": "..."})
"""

from __future__ import annotations

from pathlib import Path

from ._version import __version__
from .env import EnvRecord
from .session import Session

__all__ = ["session"]


def session(
    *,
    agent_id: str,
    root: str | Path,
    env: EnvRecord | None = None,
    trace_id: bytes | None = None,
) -> Session:
    """Create a new capture session.

    Used as a context manager:

        with replayd.trace.session(agent_id="...", root="./traces") as sess:
            ...

    If `env` is omitted, an empty EnvRecord is used. This is acceptable for
    MemoryOp-only sessions where no LLM or tool is involved.
    """
    if env is None:
        env = EnvRecord(replayd_version=__version__)
    return Session(
        agent_id=agent_id,
        root=Path(root),
        env=env,
        replayd_version=__version__,
        trace_id=trace_id,
    )
