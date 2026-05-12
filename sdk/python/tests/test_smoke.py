"""Smoke test — replaces with real tests once the SDK has a surface."""

import replayd


def test_version_exposed() -> None:
    assert isinstance(replayd.__version__, str)
