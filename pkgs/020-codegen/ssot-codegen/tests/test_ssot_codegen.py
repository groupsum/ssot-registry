import ssot_codegen


def test_public_import() -> None:
    assert ssot_codegen.__name__ == 'ssot_codegen'
