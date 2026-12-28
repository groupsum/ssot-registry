import ssot_contracts


def test_public_import() -> None:
    assert ssot_contracts.__name__ == 'ssot_contracts'
