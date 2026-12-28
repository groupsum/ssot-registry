from __future__ import annotations

import json
import unittest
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


if __name__ == "__main__":
    unittest.main()
