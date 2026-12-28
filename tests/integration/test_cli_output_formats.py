from __future__ import annotations

import json
import os
import shutil
import unittest
from csv import DictReader, reader
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tests.helpers import run_cli, temp_repo_from_fixture


class CliOutputFormatsTests(unittest.TestCase):
    def test_list_command_supports_yaml_and_csv(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        yaml_result = run_cli("--output-format", "yaml", "feature", "list", str(repo))
        self.assertEqual(yaml_result.returncode, 0, yaml_result.stderr)
        self.assertIn("-\n", yaml_result.stdout)
        self.assertIn("id:", yaml_result.stdout)

        csv_result = run_cli("--output-format", "csv", "feature", "list", str(repo))
        self.assertEqual(csv_result.returncode, 0, csv_result.stderr)
        rows = list(DictReader(StringIO(csv_result.stdout)))
        self.assertEqual(rows[0]["id"], "feat:rfc.9000.connection-migration")
        self.assertEqual(rows[0]["title"], "RFC 9000 connection migration")

    def test_csv_files_preserve_record_and_field_newlines(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        description = 'first, "quoted"\nsecond'
        update = run_cli(
            "feature", "update", str(repo), "--id", "feat:rfc.9000.connection-migration", "--description", description
        )
        self.assertEqual(update.returncode, 0, update.stderr)

        features = repo / "features.csv"
        registry = repo / "registry.csv"
        for path, args in (
            (features, ("--output-format", "csv", "--output-file", str(features), "feature", "list", str(repo))),
            (registry, ("registry", "export", str(repo), "--format", "csv", "--output", str(registry))),
        ):
            with self.subTest(path=path.name):
                result = run_cli(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                raw = path.read_bytes()
                self.assertNotIn(b"\r\r\n", raw)
                self.assertEqual(raw.count(b"\r\n"), 2)
                with path.open(encoding="utf-8", newline="") as stream:
                    header, row = reader(stream)
                self.assertEqual(len(header), len(row))
                if path == features:
                    self.assertEqual(row[header.index("description")], description)
                else:
                    entries = json.loads(row[header.index("features")])
                    self.assertEqual(entries[0]["description"], description)

    def test_list_table_keeps_multiline_description_on_one_row(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        feature_id = "feat:rfc.9000.connection-migration"
        for description in ("first\nsecond", "first\r\nsecond"):
            with self.subTest(description=repr(description)):
                update = run_cli("feature", "update", str(repo), "--id", feature_id, "--description", description)
                self.assertEqual(update.returncode, 0, update.stderr)

                result = run_cli("--output-format", "df", "feature", "list", str(repo))
                self.assertEqual(result.returncode, 0, result.stderr)
                header, _, row = result.stdout.strip().splitlines()
                self.assertIn(r"first\nsecond", row)
                self.assertEqual(row.index(feature_id), header.index("id", header.index("description")))

                json_result = run_cli("--output-format", "json", "feature", "list", str(repo))
                self.assertEqual(json_result.returncode, 0, json_result.stderr)
                self.assertEqual(json.loads(json_result.stdout)[0]["description"], description)

    def test_registry_export_supports_toml(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        result = run_cli("registry", "export", str(repo), "--format", "toml")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        export_path = Path(payload["output_path"])
        self.assertTrue(export_path.exists())
        self.assertIn("[program]", export_path.read_text(encoding="utf-8"))

    def test_registry_export_supports_df(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        result = run_cli("registry", "export", str(repo), "--format", "df")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        export_path = Path(payload["output_path"])
        self.assertTrue(export_path.exists())
        self.assertEqual(export_path.suffix, ".txt")
        table_text = export_path.read_text(encoding="utf-8")
        self.assertIn("schema_version", table_text)
        self.assertIn("| program", table_text)

    def test_graph_export_png_reports_missing_dot(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        empty_path = Path(temp_dir.name) / "empty-bin"
        empty_path.mkdir()
        output = repo / "missing-dot.png"

        with patch.dict(os.environ, {"PATH": str(empty_path)}):
            result = run_cli("graph", "export", str(repo), "--format", "png", "--output", str(output), cwd=empty_path)

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        payload = json.loads(result.stdout)
        self.assertIs(payload["passed"], False)
        self.assertIn("Graphviz 'dot' binary", payload["error"])
        self.assertIn("not found in PATH", payload["error"])
        self.assertFalse(output.exists())

    def test_graph_export_supports_png_when_dot_is_available(self) -> None:
        if shutil.which("dot") is None:
            self.skipTest("dot is not installed")

        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        result = run_cli("graph", "export", str(repo), "--format", "png")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        export_path = Path(payload["output_path"])
        self.assertTrue(export_path.exists())
        self.assertGreater(export_path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
