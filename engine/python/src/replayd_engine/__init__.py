"""Replayd replay engine — Python reference implementation.

Public surface for v0.1.0:

    from replayd_engine import load_trace, build_dag
    from replayd_engine import verify_integrity, replay_verbatim

    trace = load_trace("./my-trace")
    dag = build_dag(trace)
    integrity = verify_integrity(dag, trace.cas)
    assert integrity.ok, integrity.issues
    result = replay_verbatim(dag, trace.cas)
    assert result.ok, result.divergences
"""

from ._version import __version__
from .dag import Dag, DagError, build_dag
from .integrity import IntegrityIssue, IntegrityReport, verify_integrity
from .loader import LoadedOp, Trace, load_trace
from .verbatim import ReplayDivergence, ReplayResult, replay_verbatim

__all__ = [
    "Dag",
    "DagError",
    "IntegrityIssue",
    "IntegrityReport",
    "LoadedOp",
    "ReplayDivergence",
    "ReplayResult",
    "Trace",
    "__version__",
    "build_dag",
    "load_trace",
    "replay_verbatim",
    "verify_integrity",
]
