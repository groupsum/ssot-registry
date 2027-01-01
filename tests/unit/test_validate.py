from __future__ import annotations

import json
import unittest
from pathlib import Path

from ssot_registry.api import validate_registry
from ssot_registry.util.jsonio import stable_json_dumps

from tests.helpers import temp_repo_from_fixture


class ValidationTests(unittest.TestCase):
    def test_valid_fixture_passes(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        report = validate_registry(repo)
        self.assertTrue(report["passed"], report)

    def test_missing_claim_is_reported(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_invalid_missing_claim")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        report = validate_registry(repo)
        self.assertFalse(report["passed"])
        joined = "\n".join(report["failures"])
        self.assertIn("references missing claim", joined)

    def test_missing_evidence_row_is_reported(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_invalid_missing_evidence")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        report = validate_registry(repo)
        self.assertFalse(report["passed"])
        joined = "\n".join(report["failures"])
        self.assertIn("references missing evidence", joined)

    def test_claim_missing_feature_is_reported(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_invalid_missing_feature")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        report = validate_registry(repo)
        self.assertFalse(report["passed"])
        joined = "\n".join(report["failures"])
        self.assertIn("references missing feature", joined)

    def test_evidence_without_claim_is_reported(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        registry_path = repo / ".ssot" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["evidence"][0]["claim_ids"] = []
        registry_path.write_text(stable_json_dumps(registry), encoding="utf-8")

        report = validate_registry(repo)

        self.assertFalse(report["passed"])
        self.assertIn("evidence.evd:t3.rfc.9000.connection-migration.bundle has no linked claims", report["failures"])

    def test_test_can_link_to_evidence_without_direct_claim_link(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        registry_path = repo / ".ssot" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["claims"][0]["test_ids"] = []
        registry["claims"][0]["evidence_ids"] = []
        registry["tests"][0]["claim_ids"] = []
        registry_path.write_text(stable_json_dumps(registry), encoding="utf-8")

        report = validate_registry(repo)

        self.assertTrue(report["passed"], report)


    def test_malformed_claim_evidence_preserves_tier_diagnostics(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        claim = registry["claims"][0]
        claim["status"] = "evidenced"
        valid_ids = claim["evidence_ids"][:]
        path.write_text(stable_json_dumps(registry), encoding="utf-8")
        control = validate_registry(repo)
        self.assertTrue(control["passed"], control)
        field = f"claims.{claim['id']}.evidence_ids"
        missing = f"claims.{claim['id']} is evidenced or higher but has no linked evidence"
        insufficient = (
            f"claims.{claim['id']} is evidenced or higher but lacks passed evidence at or above claim tier {claim['tier']}"
        )
        for links, lacks_evidence in (
            ([123], True),
            ([{"id": valid_ids[0]}], True),
            ([*valid_ids, 123], False),
            ([123, *valid_ids], False),
        ):
            with self.subTest(links=links):
                claim["evidence_ids"] = links
                path.write_text(stable_json_dumps(registry), encoding="utf-8")
                before = path.read_bytes()
                report = validate_registry(repo)
                self.assertFalse(report["passed"])
                self.assertIn(f"{field} must be a list of strings", report["failures"])
                bad_id = next(link for link in links if not isinstance(link, str))
                self.assertIn(f"{field} contains a non-normalized id {bad_id!r}", report["failures"])
                self.assertEqual(missing in report["failures"], lacks_evidence)
                self.assertEqual(insufficient in report["failures"], lacks_evidence)
                self.assertEqual(path.read_bytes(), before)

    def test_issue_risk_invalid_links_preserve_validation_report(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        for suffix in ("first", "second"):
            registry["issues"].append({
                "id": f"iss:{suffix}", "title": "Issue", "status": "open",
                "severity": "high", "description": "Issue with a risk",
                "plan": {"horizon": "current", "slot": None},
                "feature_ids": [], "claim_ids": [], "test_ids": [], "evidence_ids": [],
                "risk_ids": [f"rsk:{suffix}"], "release_blocking": False,
            })
            registry["risks"].append({
                "id": f"rsk:{suffix}", "title": "Risk", "status": "active",
                "severity": "high", "description": "Risk linked to an issue",
                "feature_ids": [], "claim_ids": [], "test_ids": [], "evidence_ids": [],
                "issue_ids": [f"iss:{suffix}"], "release_blocking": False,
            })

        path.write_text(stable_json_dumps(registry), encoding="utf-8")
        control = validate_registry(repo)
        self.assertTrue(control["passed"], control)

        for section, field, entity_id in (
            ("issues", "risk_ids", "iss:first"),
            ("risks", "issue_ids", "rsk:first"),
        ):
            with self.subTest(section=section):
                row = registry[section][0]
                original = row[field]
                row[field] = [123]
                registry["risks"][1]["issue_ids"] = []
                path.write_text(stable_json_dumps(registry), encoding="utf-8")
                report = validate_registry(repo)
                self.assertFalse(report["passed"])
                self.assertIn(f"{section}.{entity_id}.{field} must be a list of strings", report["failures"])
                self.assertIn(f"{section}.{entity_id}.{field} contains a non-normalized id 123", report["failures"])
                self.assertIn(
                    "Bidirectional link drift: issues.iss:second.risk_ids contains rsk:second "
                    "but risks.rsk:second.issue_ids does not contain iss:second",
                    report["failures"],
                )
                row[field] = original


if __name__ == "__main__":
    unittest.main()
