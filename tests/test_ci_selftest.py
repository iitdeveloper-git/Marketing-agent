def test_ci_must_stop_this() -> None:
    """Deliberately wrong. This branch exists to prove that CI goes red; never merge it."""
    assert 1 + 1 == 3
