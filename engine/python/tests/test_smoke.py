import replayd_engine


def test_version_exposed() -> None:
    assert isinstance(replayd_engine.__version__, str)
