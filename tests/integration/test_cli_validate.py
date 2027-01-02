from __future__ import annotations

import json
import unittest
from copy import deepcopy
from pathlib import Path

from tests.helpers import run_cli, temp_repo_from_fixture


class CliValidateTests(unittest.TestCase):
    def test_validate_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        validate = run_cli("validate", str(repo), "--write-report")
        self.assertEqual(validate.returncode, 0, validate.stderr)
        payload = json.loads(validate.stdout)
        self.assertTrue(payload["passed"], payload)
        self.assertTrue((repo / ".ssot" / "reports" / "validation.report.json").exists())

    def test_validate_failure_fixture(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_invalid_missing_claim")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        validate = run_cli("validate", str(repo))
        self.assertEqual(validate.returncode, 1, validate.stderr)
        payload = json.loads(validate.stdout)
        self.assertFalse(payload["passed"])
        self.assertTrue(any("missing claim" in failure for failure in payload["failures"]))


    def test_malformed_claim_evidence_returns_json(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        claim = registry["claims"][0]
        claim["evidence_ids"] = [123]
        path.write_text(json.dumps(registry), encoding="utf-8")
        result = run_cli("validate", str(repo))
        self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["passed"])
        field = f"claims.{claim['id']}.evidence_ids"
        self.assertIn(f"{field} must be a list of strings", report["failures"])
        self.assertIn(f"{field} contains a non-normalized id 123", report["failures"])

    def test_malformed_issue_risk_link_report(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        created = run_cli(
            "issue", "create", str(repo), "--id", "iss:cli.defaults",
            "--title", "Example", "--description", "Example", "--no-release-blocking",
        )
        self.assertEqual(created.returncode, 0, created.stderr or created.stdout)
        valid = run_cli("validate", str(repo))
        self.assertEqual(valid.returncode, 0, valid.stderr or valid.stdout)
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        registry["issues"][0]["risk_ids"] = [123]
        path.write_text(json.dumps(registry), encoding="utf-8")
        result = run_cli("validate", str(repo), "--write-report")
        self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["passed"])
        self.assertIn("issues.iss:cli.defaults.risk_ids must be a list of strings", payload["failures"])
        self.assertIn("issues.iss:cli.defaults.risk_ids contains a non-normalized id 123", payload["failures"])
        report_path = repo / ".ssot" / "reports" / "validation.report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["failures"], payload["failures"])

    def test_malformed_feature_claim_and_test_links_return_json(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        base_registry = json.loads(path.read_text(encoding="utf-8"))

        control = run_cli("validate", str(repo))
        self.assertEqual(control.returncode, 0, control.stderr or control.stdout)
        self.assertTrue(json.loads(control.stdout)["passed"])

        for section, field in (
            ("features", "claim_ids"),
            ("features", "test_ids"),
            ("claims", "feature_ids"),
            ("tests", "feature_ids"),
        ):
            entity_id = str(base_registry[section][0]["id"])
            valid_id = str(base_registry[section][0][field][0])
            for links in ([123], [{"id": valid_id}], 123, "bad"):
                with self.subTest(section=section, field=field, links=links):
                    registry = deepcopy(base_registry)
                    registry[section][0][field] = links
                    path.write_text(json.dumps(registry), encoding="utf-8")
                    result = run_cli("validate", str(repo))
                    self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
                    payload = json.loads(result.stdout)
                    self.assertFalse(payload["passed"])
                    self.assertIn(f"{section}.{entity_id}.{field} must be a list of strings", payload["failures"])
                    if isinstance(links, list):
                        bad_id = next(item for item in links if not isinstance(item, str))
                        self.assertIn(
                            f"{section}.{entity_id}.{field} contains a non-normalized id {bad_id!r}",
                            payload["failures"],
                        )

    def test_malformed_mixed_feature_claim_ids_with_active_profile_returns_json(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        base_registry = json.loads(path.read_text(encoding="utf-8"))

        feature_id = str(base_registry["features"][0]["id"])
        t3_claim = base_registry["claims"][0]
        t3_claim_id = str(t3_claim["id"])
        t3_claim["status"] = "evidenced"
        low_claim = deepcopy(t3_claim)
        low_claim_id = "clm:rfc.9000.connection-migration.t1"
        low_claim["id"] = low_claim_id
        low_claim["tier"] = "T1"
        t3_claim["depends_on_claim_ids"] = [low_claim_id]
        base_registry["claims"].append(low_claim)
        base_registry["evidence"][0]["claim_ids"] = [t3_claim_id, low_claim_id]
        base_registry["tests"][0]["claim_ids"] = [t3_claim_id, low_claim_id]
        base_registry["profiles"].append(
            {
                "id": "prf:core.migration",
                "title": "Core migration profile",
                "description": "Active profile covering migration feature",
                "status": "active",
                "kind": "capability",
                "feature_ids": [feature_id],
                "profile_ids": [],
                "claim_tier": "T3",
                "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
            }
        )

        for mixed_links in ([t3_claim_id, 123], [123, t3_claim_id]):
            with self.subTest(mixed_links=mixed_links):
                registry = deepcopy(base_registry)
                registry["features"][0]["claim_ids"] = mixed_links
                path.write_text(json.dumps(registry), encoding="utf-8")
                result = run_cli("validate", str(repo))
                self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
                self.assertNotIn("Traceback", result.stderr)
                payload = json.loads(result.stdout)
                self.assertFalse(payload["passed"])
                self.assertIn(f"features.{feature_id}.claim_ids must be a list of strings", payload["failures"])
                self.assertIn(f"features.{feature_id}.claim_ids contains a non-normalized id 123", payload["failures"])


if __name__ == "__main__":
    unittest.main()
