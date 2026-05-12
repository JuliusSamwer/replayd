from pathlib import Path

from replayd_engine import build_dag, load_trace, verify_integrity


def test_integrity_passes_on_clean_trace(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    report = verify_integrity(dag, trace.cas)
    assert report.ok, [str(i) for i in report.issues]
    assert report.ops_checked == 5
    # 5 ops * (inputs + env) + 4 ops with outputs (READ-less here, but
    # retrieve has outputs and CAS dedup removes duplicate env_cid checks)
    assert report.blobs_checked > 0


def test_integrity_fails_when_blob_corrupted(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    # Corrupt the inputs blob of op[0] by overwriting the underlying CAS file.
    op = dag.ops[0]
    path = trace.cas._path_for(op.inputs_cid)
    path.write_bytes(b"\x00\x01\x02 not the canonical encoding")
    report = verify_integrity(dag, trace.cas)
    assert not report.ok
    assert any(i.field == "inputs_cid" for i in report.issues)


def test_integrity_fails_when_blob_missing(small_trace: Path) -> None:
    trace = load_trace(small_trace)
    dag = build_dag(trace)
    op = dag.ops[0]
    trace.cas._path_for(op.inputs_cid).unlink()
    report = verify_integrity(dag, trace.cas)
    assert not report.ok
    assert any("missing" in i.detail for i in report.issues)
