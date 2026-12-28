from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CORE_SRC_ROOT = PROJECT_ROOT / "pkgs" / "030-core" / "ssot-core" / "src"
if str(CORE_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_SRC_ROOT))

from ssot_registry import __version__
from ssot_registry.util.jsonio import stable_json_dumps

from tests.helpers import run_cli, temp_repo_from_fixture, workspace_tempdir


class CliUpgradeTests(unittest.TestCase):
    def test_upgrade_migrates_v3_repo_and_is_idempotent(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_v3_upgrade")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        validate_before = run_cli("validate", str(repo))
        self.assertEqual(validate_before.returncode, 1)
        self.assertIn("run `ssot upgrade", validate_before.stdout)

        upgrade = run_cli("upgrade", str(repo), "--target-version", __version__, "--sync-docs", "--write-report")
        self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
        payload = json.loads(upgrade.stdout)
        self.assertIn("0.1.x->0.2.1 (schema 3->4)", payload["migrations"])
        self.assertIn("migrate_v3_to_v4", payload["schema_migrations"])
        self.assertEqual(payload["to_version"], __version__)
        self.assertTrue((repo / ".ssot" / "specs" / "SPEC-0600-registry-core.yaml").exists())
        self.assertFalse((repo / ".ssot" / "specs" / "registry-core.md").exists())
        self.assertTrue((repo / ".ssot" / "reports" / "upgrade.report.json").exists())

        validate_after = run_cli("validate", str(repo))
        self.assertEqual(validate_after.returncode, 0, validate_after.stderr)

        second_upgrade = run_cli("upgrade", str(repo), "--target-version", __version__, "--sync-docs")
        self.assertEqual(second_upgrade.returncode, 0, second_upgrade.stderr)
        second_payload = json.loads(second_upgrade.stdout)
        self.assertEqual(second_payload["sync"]["adr"]["created"], [])
        self.assertEqual(second_payload["sync"]["spec"]["created"], [])

    def test_upgrade_target_version_allows_noop_for_current_version(self) -> None:
        with workspace_tempdir() as temp_dir:
            repo = Path(temp_dir) / "repo"
            repo.mkdir()
            init = run_cli("init", str(repo), "--repo-id", "repo:upgrade-noop", "--repo-name", "upgrade-noop", "--version", "1.0.0")
            self.assertEqual(init.returncode, 0, init.stderr)

            result = run_cli("upgrade", str(repo), "--target-version", __version__)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["to_version"], __version__)
            self.assertEqual(payload["migrations"], [])
            self.assertEqual(payload["schema_migrations"], [])
            self.assertFalse(payload["changed"])

    def test_upgrade_refreshes_tooling_version_on_current_schema(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        registry_path = repo / ".ssot" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["tooling"]["ssot_registry_version"] = "0.2.10"
        registry_path.write_text(stable_json_dumps(registry), encoding="utf-8")

        result = run_cli("upgrade", str(repo), "--target-version", __version__)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["passed"])
        self.assertTrue(payload["changed"])
        self.assertEqual(payload["from_version"], "0.2.10")
        self.assertEqual(payload["to_version"], __version__)

        upgraded_registry = json.loads(registry_path.read_text(encoding="utf-8"))
        self.assertEqual(upgraded_registry["tooling"]["ssot_registry_version"], __version__)
        self.assertEqual(upgraded_registry["tooling"]["last_upgraded_from_version"], "0.2.10")

    def test_upgrade_migrates_v10_repo_to_current_schema(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        registry_path = repo / ".ssot" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["schema_version"] = 10
        registry["tooling"]["ssot_registry_version"] = "0.2.7"
        registry_path.write_text(stable_json_dumps(registry), encoding="utf-8")

        upgrade = run_cli("upgrade", str(repo), "--target-version", __version__)
        self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
        payload = json.loads(upgrade.stdout)
        self.assertIn("0.2.7->0.2.7 (schema 10->0.1.0)", payload["migrations"])
        self.assertIn("0.2.10->0.2.10 (schema 0.1.0->0.2.0)", payload["migrations"])
        self.assertIn("0.2.10->0.3.0 (schema 0.2.0->0.3.0)", payload["migrations"])
        self.assertIn("0.2.10->0.4.0 (schema 0.3.0->0.4.0)", payload["migrations"])
        self.assertIn("0.4.0->0.5.0 (schema 0.4.0->0.5.0)", payload["migrations"])
        self.assertIn("0.5.0->0.6.0 (schema 0.5.0->0.6.0)", payload["migrations"])
        self.assertIn("0.6.0->0.7.0 (schema 0.6.0->0.7.0)", payload["migrations"])
        self.assertIn("0.7.0->0.8.0 (schema 0.7.0->0.8.0)", payload["migrations"])
        self.assertIn("migrate_v10_to_v0_1_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_1_0_to_v0_2_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_2_0_to_v0_3_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_3_0_to_v0_4_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_4_0_to_v0_5_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_5_0_to_v0_6_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_6_0_to_v0_7_0", payload["schema_migrations"])
        self.assertIn("migrate_v0_7_0_to_v0_8_0", payload["schema_migrations"])

        upgraded_registry = json.loads(registry_path.read_text(encoding="utf-8"))
        self.assertEqual("0.8.0", upgraded_registry["schema_version"])
        for section in ("features", "tests", "claims", "evidence"):
            self.assertTrue(all("origin" in row for row in upgraded_registry[section]))
        for feature in upgraded_registry["features"]:
            self.assertIn("spec_ids", feature)
            self.assertIn("parent_feature_ids", feature)
        for spec in upgraded_registry["specs"]:
            self.assertIn("adr_ids", spec)
        for claim in upgraded_registry["claims"]:
            self.assertIn("depends_on_claim_ids", claim)
        for release in upgraded_registry["releases"]:
            self.assertEqual(release["boundary_ids"][0], release["boundary_id"])


if __name__ == "__main__":
    unittest.main()
