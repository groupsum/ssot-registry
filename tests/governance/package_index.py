import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def verify_index() -> None:
    index = tomllib.loads((ROOT / "index.toml").read_text())
    layers = {row["id"]: row["order"] for row in index["layers"]}
    rows = index["packages"]
    members = {row["id"]: row for row in rows}
    assert len(members) == len(rows) == len({row["path"] for row in rows})
    manifests = {"pypi": "pyproject.toml", "npm": "package.json"}
    actual = {
        path.parent.relative_to(ROOT).as_posix()
        for manifest in manifests.values()
        for path in (ROOT / "pkgs").rglob(manifest)
        if not {"node_modules", "dist", "build"}.intersection(path.parts)
    }
    assert actual == {row["path"] for row in rows}
    assert not list((ROOT / "packages").glob("*/package.json"))
    for row in rows:
        path = ROOT / row["path"]
        assert path.parent.parent == ROOT / "pkgs"
        assert path.parent.name == row["layer"]
        assert path.parent.name.startswith(f"{layers[row['layer']]:03d}-")
        manifest = (path / manifests[row["ecosystem"]]).read_text(encoding="utf-8")
        if row["ecosystem"] == "npm":
            assert json.loads(manifest)["name"] == row["name"]
        else:
            assert tomllib.loads(manifest)["project"]["name"] == row["name"]
        for dependency in row.get("dependencies", []):
            assert layers[members[dependency]["layer"]] < layers[row["layer"]]
