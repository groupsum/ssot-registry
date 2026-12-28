import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_vendored_react_viewer_ci_checks_asset_freshness_and_wheel_contents() -> None:
    scripts = json.loads((ROOT / "package.json").read_text())["scripts"]
    assert "verify:lineage-graph-vendor" in scripts["test"]
    viewer = ROOT / "pkgs/035-views/ssot-lineage-graph"
    verify = json.loads((viewer / "package.json").read_text())["scripts"]["verify:vendor"]
    command, path = verify.split(" -- ")
    assert "git diff --exit-code" in command
    core = ROOT / "pkgs/030-core/ssot-core"
    assert (viewer / path).resolve() == core / "src/ssot_registry/assets/lineage_graph"
    assert "files(" in (core / "tests/test_ssot_core.py").read_text()
