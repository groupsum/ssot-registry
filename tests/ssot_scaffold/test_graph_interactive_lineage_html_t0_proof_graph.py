from __future__ import annotations

from pathlib import Path

from ssot_contracts.values import string
from ssot_registry.api import export_lineage_graph

from tests.helpers import temp_repo_from_fixture


def test_lineage_html_api_exports_self_contained_viewer() -> None:
    temp_dir = temp_repo_from_fixture("repo_valid")
    try:
        repo = Path(temp_dir.name) / "repo"
        result = export_lineage_graph(repo)
        assert result["passed"] is True
        assert result["format"] == "html"
        html = Path(string(result["output_path"])).read_text(encoding="utf-8")
        assert "window.__SSOT_LINEAGE_PAYLOAD__=" in html
        assert 'id="ssot-lineage-root"' in html
        assert "SSOT Lineage Graph" in html
        assert "feat:rfc.9000.connection-migration" in html
        assert "<script src=" not in html
        assert "<link rel=\"stylesheet\"" not in html
        assert "<link rel=\"modulepreload\"" not in html
    finally:
        temp_dir.cleanup()
