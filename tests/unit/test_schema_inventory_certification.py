from __future__ import annotations

import json
import unittest
from pathlib import Path

from ssot_contracts.schema import list_schema_names


REPO_ROOT = Path(__file__).resolve().parents[2]


class SchemaInventoryCertificationTests(unittest.TestCase):
    def test_repo_schema_tree_contains_expected_packaged_schema_inventory(self) -> None:
        packaged = set(list_schema_names())
        repo_schemas = {path.name for path in (REPO_ROOT / ".ssot" / "schemas").glob("*.json")}
        self.assertTrue(packaged.issubset(repo_schemas))
        self.assertIn("boundary.snapshot.schema.json", repo_schemas)
        self.assertIn("release.snapshot.schema.json", repo_schemas)
        self.assertIn("published.snapshot.schema.json", repo_schemas)
        self.assertIn("validation.report.schema.json", repo_schemas)
        self.assertIn("certification.report.schema.json", repo_schemas)
        self.assertIn("graph.export.schema.json", repo_schemas)

    def test_release_snapshot_schema_declares_plural_boundary_fields(self) -> None:
        schema_path = REPO_ROOT / ".ssot" / "schemas" / "release.snapshot.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))

        self.assertIn("boundaries", schema["required"])
        self.assertIn("profiles", schema["required"])
        self.assertIn("profile_evaluations", schema["required"])
        self.assertEqual(schema["properties"]["release"]["properties"]["boundary_ids"]["type"], "array")
        self.assertEqual(schema["properties"]["summary"]["properties"]["boundary_ids"]["type"], "array")
        self.assertEqual(schema["properties"]["summary"]["properties"]["boundary_count"]["type"], "integer")

    def test_registry_schema_declares_workspace_fields_with_local_definitions(self) -> None:
        schema = json.loads((REPO_ROOT / ".ssot/schemas/registry.schema.json").read_text(encoding="utf-8"))
        defs = schema["$defs"]
        self.assertEqual(defs["repo"]["properties"]["managed_docs"]["$ref"], "#/$defs/managedDocs")
        self.assertIn("source_locks", defs["managedDocs"]["required"])
        for name in ("adr", "spec"):
            self.assertIn("catalog_source", defs[name]["properties"])
        for section, field in (
            ("boundary", "workspace_members"), ("release", "workspace_components"), ("release", "delivery_requirements"),
        ):
            ref = defs[section]["properties"][field]["items"]["$ref"]
            self.assertTrue(ref.startswith("#/$defs/"))
            self.assertIn(ref.removeprefix("#/$defs/"), defs)
        self.assertIn("workspace_certification_digest", defs["release"]["properties"])
