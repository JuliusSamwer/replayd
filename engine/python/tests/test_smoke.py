import replayd_engine


def test_version_exposed() -> None:
    assert isinstance(replayd_engine.__version__, str)


def test_public_api_importable() -> None:
    assert replayd_engine.load_trace is not None
    assert replayd_engine.build_dag is not None
    assert replayd_engine.verify_integrity is not None
    assert replayd_engine.replay_verbatim is not None
