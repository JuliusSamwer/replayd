"""Smoke test — version is exposed and public API is importable."""

import replayd


def test_version_exposed() -> None:
    assert isinstance(replayd.__version__, str)


def test_public_api_importable() -> None:
    # If any of these fail, the package's public surface regressed.
    assert replayd.trace is not None
    assert replayd.memory_op is not None
    assert replayd.AgentOp is not None
    assert replayd.MemoryOpPayload is not None
    assert replayd.Cid is not None
    assert replayd.HashAlgorithm is not None
    assert replayd.Determinism is not None
