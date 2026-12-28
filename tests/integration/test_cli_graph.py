from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.helpers import run_cli, temp_repo_from_fixture


class CliGraphSurfaceTests(unittest.TestCase):
    def test_graph_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        create = run_cli(
            "feature",
            "create",
            str(repo),
            "--id",
            "feat:graph.requires",
            "--title",
            "Graph requires feature",
            "--requires",
            "feat:rfc.9000.connection-migration",
        )
        self.assertEqual(create.returncode, 0, create.stderr)

        export_json = run_cli("graph", "export", str(repo), "--format", "json")
        self.assertEqual(export_json.returncode, 0, export_json.stderr)
        payload = json.loads(Path(json.loads(export_json.stdout)["output_path"]).read_text(encoding="utf-8"))
        self.assertTrue(any(edge["type"] == "REQUIRES" for edge in payload["edges"]))

        export_dot = run_cli("graph", "export", str(repo), "--format", "dot")
        self.assertEqual(export_dot.returncode, 0, export_dot.stderr)
        dot_text = Path(json.loads(export_dot.stdout)["output_path"]).read_text(encoding="utf-8")
        self.assertIn("REQUIRES", dot_text)

        lineage = run_cli("graph", "lineage", str(repo))
        self.assertEqual(lineage.returncode, 0, lineage.stderr)
        lineage_payload = json.loads(lineage.stdout)
        self.assertEqual(lineage_payload["format"], "html")
        self.assertFalse(lineage_payload["opened"])
        html = Path(lineage_payload["output_path"]).read_text(encoding="utf-8")
        self.assertIn("SSOT Lineage Graph", html)
        self.assertIn("Lineage View Modes", html)
        self.assertIn("Export Payload JSON", html)
        self.assertIn("feat:graph.requires", html)

    def test_lineage_rejects_directory_output(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        lineage = run_cli("graph", "lineage", str(repo), "--output", str(repo))

        self.assertNotEqual(lineage.returncode, 0)
        payload = json.loads(lineage.stdout)
        self.assertFalse(payload["passed"])
        self.assertIn("must be a file, not a directory", payload["error"])

    def test_graph_commands_return_structured_error_for_malformed_registry(self) -> None:
        cases: list[tuple[str, str, object, tuple[str, ...]]] = [
            (
                "spec_ids_item",
                "spec_ids",
                [123],
                ("features[feat:rfc.9000.connection-migration]", "spec_ids[0]", "string", "int"),
            ),
            (
                "spec_ids_none",
                "spec_ids",
                None,
                ("features[feat:rfc.9000.connection-migration]", "spec_ids", "list of strings", "NoneType"),
            ),
            (
                "numeric_id",
                "id",
                123,
                ("features[0]", "id", "string", "int"),
            ),
            (
                "numeric_title",
                "title",
                123,
                ("features[feat:rfc.9000.connection-migration]", "title", "string", "int"),
            ),
        ]
        commands = (
            ("json", ("graph", "export", "{repo}", "--format", "json")),
            ("dot", ("graph", "export", "{repo}", "--format", "dot")),
            ("lineage", ("graph", "lineage", "{repo}")),
        )

        for case_name, field, value, expected_parts in cases:
            temp_dir = temp_repo_from_fixture("repo_valid")
            self.addCleanup(temp_dir.cleanup)
            repo = Path(temp_dir.name) / "repo"
            registry_path = repo / ".ssot" / "registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            registry["features"][0][field] = value
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            before_registry = registry_path.read_bytes()

            for cmd_name, template in commands:
                with self.subTest(case=case_name, command=cmd_name):
                    base_args = tuple(part.format(repo=repo) for part in template)
                    missing_output = repo / f"{case_name}-{cmd_name}.missing"
                    existing_output = repo / f"{case_name}-{cmd_name}.existing"
                    sentinel = b"preserve-existing-content"
                    existing_output.write_bytes(sentinel)

                    missing_result = run_cli(*base_args, "--output", str(missing_output))
                    self.assertEqual(missing_result.returncode, 1)
                    self.assertNotIn("Traceback", missing_result.stderr)
                    payload = json.loads(missing_result.stdout)
                    self.assertIs(payload["passed"], False)
                    for part in expected_parts:
                        self.assertIn(part, payload["error"])
                    self.assertFalse(missing_output.exists())

                    existing_result = run_cli(*base_args, "--output", str(existing_output))
                    self.assertEqual(existing_result.returncode, 1)
                    self.assertNotIn("Traceback", existing_result.stderr)
                    existing_payload = json.loads(existing_result.stdout)
                    self.assertIs(existing_payload["passed"], False)
                    self.assertEqual(existing_output.read_bytes(), sentinel)

                    self.assertEqual(registry_path.read_bytes(), before_registry)


if __name__ == "__main__":
    unittest.main()
