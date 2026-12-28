import ssot_pack_contracts


def test_public_import() -> None:
    assert ssot_pack_contracts.__name__ == 'ssot_pack_contracts'
