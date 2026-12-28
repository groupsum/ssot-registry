import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_workflow_rejects_stale_vendored_lineage_assets() -> None:
    release = (ROOT / ".github/workflows/prepare-release.yml").read_text(encoding="utf-8")

    assert "reusable-monorepo-npm-release.yml@" in release
    scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
    assert "verify:lineage-graph-vendor" in scripts["test"]
    assert "verify:vendor" in scripts["verify:lineage-graph-vendor"]


def test_graph_api_does_not_ship_stale_inline_lineage_template() -> None:
    graph_api = (ROOT / "pkgs/030-core/ssot-core/src/ssot_registry/api/graph.py").read_text(encoding="utf-8")

    assert "_LINEAGE_HTML_TEMPLATE" not in graph_api
    assert "_render_lineage_html(payload)" in graph_api
