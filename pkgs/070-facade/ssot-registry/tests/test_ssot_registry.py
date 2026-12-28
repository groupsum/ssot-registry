import ssot_registry


def test_public_import() -> None:
    assert ssot_registry.__name__ == 'ssot_registry'
