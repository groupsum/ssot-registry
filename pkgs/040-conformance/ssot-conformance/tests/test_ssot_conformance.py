import ssot_conformance


def test_public_import() -> None:
    assert ssot_conformance.__name__ == 'ssot_conformance'
