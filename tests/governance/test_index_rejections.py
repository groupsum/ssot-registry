"""Exercise invalid dependency directions without mutating the real workspace."""

from pathlib import Path

import pytest

from tests.governance import package_index


@pytest.mark.parametrize("forbidden", ["base", "other", "viewer"])
def test_rejects_self_peer_and_upward_edges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forbidden: str
) -> None:
    monkeypatch.setattr(package_index, "ROOT", tmp_path)
    index = tmp_path / "index.toml"
    layers = {"000-base": 0, "010-views": 10}
    rows = [
        f'[[layers]]\nid = "{layer}"\norder = {order}\n'
        for layer, order in layers.items()
    ]
    for name, layer in (
        ("viewer", "010-views"),
        ("other", "000-base"),
        ("base", "000-base"),
    ):
        location = f"pkgs/{layer}/{name}"
        member = tmp_path / location
        member.mkdir(parents=True)
        (member / "pyproject.toml").write_text(
            f'[project]\nname = "{name}"\n', encoding="utf-8"
        )
        rows.append(
            f'[[packages]]\nid = "{name}"\nname = "{name}"\nlayer = "{layer}"\n'
            f'path = "{location}"\necosystem = "pypi"\n'
        )
        if name == "viewer":
            rows.append('dependencies = ["base"]\n')
    valid = "".join(rows)
    index.write_text(valid, encoding="utf-8")
    package_index.verify_index()
    index.write_text(valid + f'dependencies = ["{forbidden}"]\n', encoding="utf-8")
    with pytest.raises(AssertionError):
        package_index.verify_index()
