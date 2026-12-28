from __future__ import annotations

import json
import unittest
from collections.abc import Mapping
from pathlib import Path
from typing import cast
from unittest.mock import patch

from ssot_contracts.values import string
from ssot_registry.api import export_graph, export_lineage_graph
from ssot_registry.api.graph import _lineage_payload
from ssot_registry.graph.export_dot import build_graph_dot
from ssot_views.graph import build_graph_json

from tests.helpers import temp_repo_from_fixture


class GraphExportTests(unittest.TestCase):
    def test_graph_export_json(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        result = export_graph(repo, output_format="json")
        self.assertTrue(result["passed"])
        payload = json.loads(Path(string(result["output_path"])).read_text(encoding="utf-8"))
        node_ids = {node["id"] for node in payload["nodes"]}
        self.assertIn("feat:rfc.9000.connection-migration", node_ids)
        feature_node = next(node for node in payload["nodes"] if node["id"] == "feat:rfc.9000.connection-migration")
        self.assertEqual(feature_node["title"], "RFC 9000 connection migration")
        self.assertTrue(any(edge["type"] == "ASSERTS" for edge in payload["edges"]))

    def test_graph_export_dot(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        result = export_graph(repo, output_format="dot")
        self.assertTrue(result["passed"])
        dot_text = Path(string(result["output_path"])).read_text(encoding="utf-8")
        self.assertIn("digraph ssot_registry", dot_text)
        self.assertIn("feat:rfc.9000.connection-migration", dot_text)
        self.assertIn(
            r'label="RFC 9000 connection migration\nfeat:rfc.9000.connection-migration\n(feature)"',
            dot_text,
        )

    def test_dot_label_keeps_user_text_escaped(self) -> None:
        registry = {"features": [{"id": "feat:demo", "title": 'A "quote" and \\path\nnext'}]}
        self.assertIn(
            r'label="A \"quote\" and \\path\nnext\nfeat:demo\n(feature)"',
            build_graph_dot(registry),
        )

    def test_lineage_graph_export_html(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        result = export_lineage_graph(repo)
        self.assertTrue(result["passed"])
        self.assertEqual(result["format"], "html")
        html = Path(string(result["output_path"])).read_text(encoding="utf-8")
        self.assertIn("<title>SSOT Lineage Graph</title>", html)
        self.assertIn("SSOT Lineage", html)
        self.assertIn("Interactive Viewer", html)
        self.assertIn("Lineage View Modes", html)
        self.assertIn("Registry Index", html)
        self.assertIn("No Element Selected", html)
        self.assertIn("Upstream Ancestors", html)
        self.assertIn("Downstream Relations", html)
        self.assertIn("Export Payload JSON", html)
        self.assertIn("window.__SSOT_LINEAGE_PAYLOAD__", html)
        self.assertIn("feat:rfc.9000.connection-migration", html)
        self.assertNotIn("https://cdn.tailwindcss.com", html)
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("<script src=", html)
        self.assertNotIn('<link rel="stylesheet"', html)
        self.assertNotIn('<link rel="modulepreload"', html)

    def test_lineage_payload_matches_current_react_viewer_schema(self) -> None:
        registry = {
            "repo": {"id": "repo:demo", "name": "Demo", "version": "1.2.3", "repository_url": "https://example.invalid/repo"},
            "schema_version": "1.0",
            "features": [
                {
                    "id": "feat:demo",
                    "title": "Demo feature",
                    "description": "Feature description",
                    "status": "active",
                    "origin": "repo-local",
                    "path": "src/demo.py",
                    "tags": ["graph"],
                    "pack_ids": ["pack:demo"],
                    "plan": {"target_claim_tier": "T2"},
                    "spec_ids": ["spc:demo"],
                }
            ],
            "specs": [{"id": "spc:demo", "title": "Demo spec", "status": "active"}],
            "claims": [],
            "adrs": [],
            "tests": [],
            "evidence": [],
            "issues": [],
            "risks": [],
            "boundaries": [],
            "releases": [],
            "profiles": [],
        }

        payload = _lineage_payload(registry)
        feature = next(node for node in payload["nodes"] if node["id"] == "feat:demo")
        edge = next(edge for edge in payload["edges"] if edge["from"] == "feat:demo" and edge["to"] == "spc:demo")

        self.assertEqual(payload["schemaVersion"], "2")
        self.assertEqual(payload["registry"]["schemaVersion"], "1.0")
        self.assertEqual(payload["package"]["repositoryUrl"], "https://example.invalid/repo")
        self.assertEqual(feature["title"], "Demo feature")
        self.assertEqual(feature["description"], "Feature description")
        self.assertEqual(feature["originKind"], "repo-local")
        self.assertEqual(feature["source"]["path"], "src/demo.py")
        self.assertEqual(feature["tags"], ["graph"])
        self.assertEqual(feature["packs"], ["pack:demo"])
        self.assertEqual(feature["proof"]["claimTier"], "T2")
        self.assertEqual(feature["metrics"]["downstreamCount"], 1)
        self.assertEqual(edge["status"], "active")
        self.assertEqual(edge["originKind"], "direct")

    def test_dot_export_escapes_newlines_in_ids(self) -> None:
        registry = {
            "features": [{"id": "feat:line\nbreak", "title": "Feature", "description": "", "implementation_status": "absent", "plan": {"horizon": "backlog"}, "lifecycle": {"stage": "active"}, "spec_ids": [], "claim_ids": [], "test_ids": [], "requires": [], "parent_feature_ids": []}],
            "adrs": [],
            "specs": [],
            "tests": [],
            "claims": [],
            "evidence": [],
            "issues": [],
            "risks": [],
            "boundaries": [],
            "releases": [],
        }
        dot_text = build_graph_dot(registry)
        self.assertNotIn('feat:line\nbreak" [label="feat:line\nbreak\n', dot_text)
        self.assertIn('feat:line\\nbreak', dot_text)

    def test_graph_export_includes_spec_to_adr_and_derived_feature_edges(self) -> None:
        registry = {
            "features": [
                {
                    "id": "feat:demo.spec-adr",
                    "title": "Feature",
                    "description": "",
                    "implementation_status": "implemented",
                    "plan": {"horizon": "current", "target_claim_tier": "T1", "slot": None, "target_lifecycle_stage": "active"},
                    "lifecycle": {"stage": "active", "replacement_feature_ids": [], "note": None},
                    "spec_ids": ["spc:demo.spec-adr"],
                    "claim_ids": [],
                    "test_ids": [],
                    "requires": [],
                    "parent_feature_ids": [],
                }
            ],
            "specs": [{"id": "spc:demo.spec-adr", "adr_ids": ["adr:demo.decision"]}],
            "adrs": [{"id": "adr:demo.decision"}],
            "tests": [],
            "claims": [],
            "evidence": [],
            "issues": [],
            "risks": [],
            "boundaries": [],
            "releases": [],
            "profiles": [],
        }
        graph = build_graph_json(registry)
        self.assertIn({"type": "SPECIFIED_BY", "from": "feat:demo.spec-adr", "to": "spc:demo.spec-adr"}, graph["edges"])
        self.assertIn({"type": "DECIDED_BY", "from": "spc:demo.spec-adr", "to": "adr:demo.decision"}, graph["edges"])
        self.assertIn({"type": "DECIDED_BY", "from": "feat:demo.spec-adr", "to": "adr:demo.decision"}, graph["edges"])

    def test_graph_export_includes_feature_parent_contains_edges(self) -> None:
        registry = {
            "features": [
                {"id": "feat:demo.parent", "parent_feature_ids": []},
                {"id": "feat:demo.leaf", "parent_feature_ids": ["feat:demo.parent"]},
            ],
            "specs": [],
            "adrs": [],
            "tests": [],
            "claims": [],
            "evidence": [],
            "issues": [],
            "risks": [],
            "boundaries": [],
            "releases": [],
            "profiles": [],
        }
        graph = build_graph_json(registry)
        self.assertIn({"type": "CONTAINS", "from": "feat:demo.parent", "to": "feat:demo.leaf"}, graph["edges"])

    def test_graph_export_includes_all_release_boundaries(self) -> None:
        registry = {
            "features": [],
            "specs": [],
            "adrs": [],
            "tests": [],
            "claims": [],
            "evidence": [],
            "issues": [],
            "risks": [],
            "boundaries": [{"id": "bnd:a"}, {"id": "bnd:b"}],
            "releases": [{"id": "rel:demo", "boundary_id": "bnd:a", "boundary_ids": ["bnd:a", "bnd:b"]}],
            "profiles": [],
        }
        graph = build_graph_json(registry)
        self.assertIn({"type": "USES_BOUNDARY", "from": "rel:demo", "to": "bnd:a"}, graph["edges"])
        self.assertIn({"type": "USES_BOUNDARY", "from": "rel:demo", "to": "bnd:b"}, graph["edges"])

    def test_graph_export_uses_evidence_centered_proof_edges(self) -> None:
        registry = {
            "features": [{"id": "feat:demo", "title": "Demo"}],
            "specs": [],
            "adrs": [],
            "tests": [{"id": "tst:demo", "title": "Demo test", "evidence_ids": ["evd:demo"], "claim_ids": []}],
            "claims": [{"id": "clm:demo", "title": "Demo claim", "test_ids": [], "evidence_ids": []}],
            "evidence": [{"id": "evd:demo", "title": "Demo evidence", "test_ids": ["tst:demo"], "claim_ids": ["clm:demo"]}],
            "issues": [],
            "risks": [],
            "boundaries": [],
            "releases": [],
            "profiles": [],
        }

        graph = build_graph_json(registry)

        self.assertIn({"type": "PRODUCES", "from": "tst:demo", "to": "evd:demo"}, graph["edges"])
        self.assertIn({"type": "SUPPORTS", "from": "evd:demo", "to": "clm:demo"}, graph["edges"])
        self.assertNotIn({"type": "VERIFIES", "from": "tst:demo", "to": "clm:demo"}, graph["edges"])
        self.assertNotIn({"type": "DERIVES_FROM", "from": "evd:demo", "to": "tst:demo"}, graph["edges"])

    def test_graph_export_omits_missing_none_and_empty_titles(self) -> None:
        registry = {
            "features": [
                {"id": "feat:omitted"},
                {"id": "feat:none", "title": None},
                {"id": "feat:empty", "title": ""},
                {"id": "feat:named", "title": "Named feature"},
            ],
        }
        graph = build_graph_json(registry)
        nodes_by_id = {node["id"]: node for node in graph["nodes"]}
        self.assertNotIn("title", nodes_by_id["feat:omitted"])
        self.assertNotIn("title", nodes_by_id["feat:none"])
        self.assertNotIn("title", nodes_by_id["feat:empty"])
        self.assertEqual(nodes_by_id["feat:named"]["title"], "Named feature")

    def test_graph_export_deduplicates_release_boundary_ids_and_validates_fallback(self) -> None:
        dedup = build_graph_json(
            {"releases": [{"id": "rel:demo", "boundary_ids": ["bnd:b", "bnd:a", "bnd:b"]}]}
        )
        self.assertEqual(
            dedup["edges"],
            [
                {"type": "USES_BOUNDARY", "from": "rel:demo", "to": "bnd:b"},
                {"type": "USES_BOUNDARY", "from": "rel:demo", "to": "bnd:a"},
            ],
        )

        for release in (
            {"id": "rel:missing", "boundary_id": "bnd:fallback"},
            {"id": "rel:none", "boundary_ids": None, "boundary_id": "bnd:fallback"},
            {"id": "rel:empty", "boundary_ids": [], "boundary_id": "bnd:fallback"},
        ):
            with self.subTest(release=release):
                graph = build_graph_json({"releases": [release]})
                self.assertEqual(
                    graph["edges"],
                    [{"type": "USES_BOUNDARY", "from": release["id"], "to": "bnd:fallback"}],
                )

    def test_graph_export_rejects_malformed_nodes_and_links_with_context(self) -> None:
        cases: list[tuple[str, dict[str, object], tuple[str, ...]]] = [
            (
                "non_list_section",
                {"features": "bad"},
                ("features", "list of JSON objects", "str"),
            ),
            (
                "none_section",
                {"features": None},
                ("features", "list of JSON objects", "NoneType"),
            ),
            (
                "non_object_record",
                {"features": ["bad"]},
                ("features[0]", "JSON object", "str"),
            ),
            (
                "non_string_key_record",
                {"features": [{1: "bad"}]},
                ("features[0]", "JSON object with string keys"),
            ),
            (
                "missing_id",
                {"features": [{"title": "No ID"}]},
                ("features[0]", "id", "string"),
            ),
            (
                "numeric_id",
                {"features": [{"id": 123, "title": "Bad ID"}]},
                ("features[0]", "id", "string", "int"),
            ),
            (
                "numeric_title",
                {"features": [{"id": "feat:demo", "title": 123}]},
                ("features[feat:demo]", "title", "string", "int"),
            ),
            (
                "false_title",
                {"features": [{"id": "feat:demo", "title": False}]},
                ("features[feat:demo]", "title", "string", "bool"),
            ),
            (
                "zero_title",
                {"features": [{"id": "feat:demo", "title": 0}]},
                ("features[feat:demo]", "title", "string", "int"),
            ),
            (
                "list_title",
                {"features": [{"id": "feat:demo", "title": []}]},
                ("features[feat:demo]", "title", "string", "list"),
            ),
            (
                "malformed_spec_ids_item",
                {"features": [{"id": "feat:demo", "spec_ids": [123]}]},
                ("features[feat:demo]", "spec_ids[0]", "string", "int"),
            ),
            (
                "non_list_spec_ids_int",
                {"features": [{"id": "feat:demo", "spec_ids": 123}]},
                ("features[feat:demo]", "spec_ids", "list of strings", "int"),
            ),
            (
                "non_list_spec_ids_false",
                {"features": [{"id": "feat:demo", "spec_ids": False}]},
                ("features[feat:demo]", "spec_ids", "list of strings", "bool"),
            ),
            (
                "non_list_spec_ids_str",
                {"features": [{"id": "feat:demo", "spec_ids": "spc:demo"}]},
                ("features[feat:demo]", "spec_ids", "list of strings", "str"),
            ),
            (
                "none_spec_ids",
                {"features": [{"id": "feat:demo", "spec_ids": None}]},
                ("features[feat:demo]", "spec_ids", "list of strings", "NoneType"),
            ),
            (
                "release_boundary_ids_false",
                {"releases": [{"id": "rel:demo", "boundary_ids": False, "boundary_id": "bnd:a"}]},
                ("releases[rel:demo]", "boundary_ids", "list of strings", "bool"),
            ),
            (
                "release_boundary_ids_zero",
                {"releases": [{"id": "rel:demo", "boundary_ids": 0, "boundary_id": "bnd:a"}]},
                ("releases[rel:demo]", "boundary_ids", "list of strings", "int"),
            ),
            (
                "release_boundary_ids_item",
                {"releases": [{"id": "rel:demo", "boundary_ids": [123], "boundary_id": "bnd:a"}]},
                ("releases[rel:demo]", "boundary_ids[0]", "string", "int"),
            ),
            (
                "release_missing_boundary_id",
                {"releases": [{"id": "rel:demo", "boundary_ids": []}]},
                ("releases[rel:demo]", "boundary_id", "string"),
            ),
            (
                "release_numeric_boundary_id",
                {"releases": [{"id": "rel:demo", "boundary_ids": None, "boundary_id": 123}]},
                ("releases[rel:demo]", "boundary_id", "string", "int"),
            ),
            (
                "boundary_feature_ids_item",
                {"boundaries": [{"id": "bnd:demo", "feature_ids": [123]}]},
                ("boundaries[bnd:demo]", "feature_ids[0]", "string", "int"),
            ),
            (
                "profile_profile_ids_item",
                {"profiles": [{"id": "prf:demo", "profile_ids": [123]}]},
                ("profiles[prf:demo]", "profile_ids[0]", "string", "int"),
            ),
            (
                "spec_adr_ids_item",
                {"specs": [{"id": "spc:demo", "adr_ids": [123]}]},
                ("specs[spc:demo]", "adr_ids[0]", "string", "int"),
            ),
            (
                "claim_feature_ids_item",
                {"claims": [{"id": "clm:demo", "feature_ids": [123]}]},
                ("claims[clm:demo]", "feature_ids[0]", "string", "int"),
            ),
            (
                "claim_feature_ids_none",
                {"claims": [{"id": "clm:demo", "feature_ids": None}]},
                ("claims[clm:demo]", "feature_ids", "list of strings", "NoneType"),
            ),
            (
                "evidence_test_ids_item",
                {"evidence": [{"id": "evd:demo", "test_ids": [123]}]},
                ("evidence[evd:demo]", "test_ids[0]", "string", "int"),
            ),
            (
                "issue_risk_ids_item",
                {"issues": [{"id": "iss:demo", "risk_ids": [123]}]},
                ("issues[iss:demo]", "risk_ids[0]", "string", "int"),
            ),
            (
                "risk_issue_ids_item",
                {"risks": [{"id": "rsk:demo", "issue_ids": [123]}]},
                ("risks[rsk:demo]", "issue_ids[0]", "string", "int"),
            ),
        ]

        for name, registry, expected_parts in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError) as ctx:
                    build_graph_json(registry)
                message = str(ctx.exception)
                for part in expected_parts:
                    self.assertIn(part, message)

    def test_graph_export_rejects_non_mapping_root_with_context(self) -> None:
        cases: list[tuple[str, object, tuple[str, ...]]] = [
            ("none_root", None, ("registry", "JSON object with string keys", "NoneType")),
            ("list_root", [], ("registry", "JSON object with string keys", "list")),
            ("int_root", 123, ("registry", "JSON object with string keys", "int")),
            ("non_string_key_root", {1: []}, ("registry", "JSON object with string keys", "non-string key")),
        ]
        for name, root, expected_parts in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError) as ctx:
                    build_graph_json(cast("Mapping[str, object]", root))
                message = str(ctx.exception)
                for part in expected_parts:
                    self.assertIn(part, message)

    def test_graph_export_image_rejects_malformed_input_before_rendering(self) -> None:
        for image_format in ("png", "svg"):
            with self.subTest(image_format=image_format):
                temp_dir = temp_repo_from_fixture("repo_valid")
                self.addCleanup(temp_dir.cleanup)
                repo = Path(temp_dir.name) / "repo"
                registry_path = repo / ".ssot" / "registry.json"
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                registry["features"][0]["spec_ids"] = [123]
                registry_path.write_text(json.dumps(registry), encoding="utf-8")
                before_registry = registry_path.read_bytes()

                missing_output = repo / f"missing.{image_format}"
                existing_output = repo / f"existing.{image_format}"
                sentinel = b"existing-image-bytes"
                existing_output.write_bytes(sentinel)

                with patch("ssot_registry.api.graph._render_dot_image") as render_mock:
                    with self.assertRaises(ValueError) as ctx:
                        export_graph(repo, output_format=image_format, output=str(missing_output))
                    message = str(ctx.exception)
                    self.assertIn("features[feat:rfc.9000.connection-migration]", message)
                    self.assertIn("spec_ids[0]", message)
                    self.assertIn("string", message)
                    render_mock.assert_not_called()
                    self.assertFalse(missing_output.exists())

                    with self.assertRaises(ValueError):
                        export_graph(repo, output_format=image_format, output=str(existing_output))
                    render_mock.assert_not_called()
                    self.assertEqual(existing_output.read_bytes(), sentinel)

                self.assertEqual(registry_path.read_bytes(), before_registry)


if __name__ == "__main__":
    unittest.main()
