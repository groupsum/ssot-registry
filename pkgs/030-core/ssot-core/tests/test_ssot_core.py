from importlib.metadata import version
from importlib.resources import files

import ssot_registry


def test_runtime_and_offline_viewer() -> None:
    assert ssot_registry.__version__ == version("ssot-core")
    assets = files("ssot_registry.assets.lineage_graph")
    for name in ("ssot-lineage-graph.js", "ssot-lineage-graph.css", "manifest.json"):
        assert assets.joinpath(name).read_bytes()
