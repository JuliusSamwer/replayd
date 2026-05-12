"""Command-line entry point for the replay engine.

Usage:
    python -m replayd_engine verify <trace-dir>
    python -m replayd_engine verbatim <trace-dir>

Exit code is 0 on success, 1 on failure.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .dag import DagError, build_dag
from .integrity import verify_integrity
from .loader import load_trace
from .verbatim import replay_verbatim


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="replayd-engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    verify = sub.add_parser("verify", help="DAG + CAS integrity check")
    verify.add_argument("trace_dir", type=Path)

    verbatim = sub.add_parser("verbatim", help="verbatim replay (byte-equality on VERBATIM ops)")
    verbatim.add_argument("trace_dir", type=Path)

    args = parser.parse_args(argv)

    trace = load_trace(args.trace_dir)
    print(f"loaded {len(trace.ops)} ops from {args.trace_dir}")

    try:
        dag = build_dag(trace)
    except DagError as e:
        print(f"DAG validation failed: {e}", file=sys.stderr)
        return 1

    integrity = verify_integrity(dag, trace.cas)
    print(
        f"integrity: ok={integrity.ok}  ops={integrity.ops_checked}  "
        f"blobs={integrity.blobs_checked}"
    )
    if not integrity.ok:
        for issue in integrity.issues[:10]:
            print(f"  ! {issue}", file=sys.stderr)
        return 1

    if args.cmd == "verify":
        return 0

    # verbatim
    result = replay_verbatim(dag, trace.cas)
    print(
        f"verbatim: ok={result.ok}  verbatim={result.ops_replayed_verbatim}  "
        f"advisory={result.ops_skipped_advisory}  none={result.ops_skipped_none}  "
        f"non_memory={result.ops_skipped_non_memory}"
    )
    if not result.ok:
        for d in result.divergences[:10]:
            print(f"  ! op {d.op_id.hex()} [{d.kind}]: {d.detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
