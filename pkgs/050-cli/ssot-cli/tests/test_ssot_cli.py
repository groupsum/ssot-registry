import ssot_cli


def test_public_import() -> None:
    assert ssot_cli.__name__ == 'ssot_cli'
