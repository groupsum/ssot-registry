import ssot_views


def test_public_import() -> None:
    assert ssot_views.__name__ == 'ssot_views'
