from __future__ import annotations

import json
import unittest
from copy import deepcopy
from pathlib import Path

from ssot_contracts.values import record, strings
from ssot_registry.api import validate_registry
from ssot_registry.guards.claim_closure import evaluate_claim_guard
from ssot_registry.guards.feature_requirements import evaluate_required_feature_failures
from ssot_registry.util.jsonio import stable_json_dumps
from ssot_registry.validators.identity import build_index
from ssot_registry.validators.tiers import validate_tiers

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

    def test_malformed_feature_claim_and_test_links_preserve_validation_report(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        base_registry = json.loads(path.read_text(encoding="utf-8"))

        control = validate_registry(repo)
        self.assertTrue(control["passed"], control)

        cases = (
            ("features", "claim_ids", "claims", "feature_ids"),
            ("features", "test_ids", "tests", "feature_ids"),
            ("claims", "feature_ids", "features", "claim_ids"),
            ("tests", "feature_ids", "features", "test_ids"),
        )
        for section, field, other_section, other_field in cases:
            registry = deepcopy(base_registry)
            row = registry[section][0]
            entity_id = str(row["id"])
            valid_id = str(row[field][0])
            malformed_variants: tuple[object, ...] = (
                [123],
                [{"id": valid_id}],
                [valid_id, 123],
                [123, valid_id],
                "bad",
                123,
                None,
            )
            for links in malformed_variants:
                with self.subTest(section=section, field=field, links=links):
                    row[field] = links
                    path.write_text(stable_json_dumps(registry), encoding="utf-8")
                    before = path.read_bytes()
                    report = validate_registry(repo)
                    self.assertFalse(report["passed"])
                    self.assertIn(f"{section}.{entity_id}.{field} must be a list of strings", report["failures"])
                    if isinstance(links, list):
                        bad_id = next(item for item in links if not isinstance(item, str))
                        self.assertIn(
                            f"{section}.{entity_id}.{field} contains a non-normalized id {bad_id!r}",
                            report["failures"],
                        )
                    self.assertEqual(path.read_bytes(), before)

            for mixed_links in ([valid_id, 123], [123, valid_id]):
                with self.subTest(section=section, field=field, drift_links=mixed_links):
                    drift_registry = deepcopy(base_registry)
                    drift_row = drift_registry[section][0]
                    drift_row[field] = mixed_links
                    if section == "features":
                        drift_registry[other_section][0][other_field] = []
                        expected_drift = (
                            f"Bidirectional link drift: {section}.{entity_id}.{field} contains {valid_id} "
                            f"but {other_section}.{valid_id}.{other_field} does not contain {entity_id}"
                        )
                    else:
                        extra_feature = deepcopy(drift_registry["features"][0])
                        extra_feature["id"] = "feat:extra.drift-check"
                        extra_feature["implementation_status"] = "absent"
                        extra_feature["plan"]["horizon"] = "backlog"
                        extra_feature["plan"]["target_claim_tier"] = None
                        extra_feature["claim_ids"] = [entity_id] if section == "claims" else []
                        extra_feature["test_ids"] = [entity_id] if section == "tests" else []
                        drift_registry["features"].append(extra_feature)
                        expected_drift = (
                            f"Bidirectional link drift: features.feat:extra.drift-check.{other_field} "
                            f"contains {entity_id} but {section}.{entity_id}.{field} does not contain "
                            "feat:extra.drift-check"
                        )
                    path.write_text(stable_json_dumps(drift_registry), encoding="utf-8")
                    before = path.read_bytes()
                    report = validate_registry(repo)
                    self.assertFalse(report["passed"])
                    self.assertIn(f"{section}.{entity_id}.{field} must be a list of strings", report["failures"])
                    self.assertIn(f"{section}.{entity_id}.{field} contains a non-normalized id 123", report["failures"])
                    self.assertIn(expected_drift, report["failures"])
                    self.assertEqual(path.read_bytes(), before)

    def test_validate_tiers_handles_malformed_feature_claim_ids(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        base_registry = json.loads((repo / ".ssot" / "registry.json").read_text(encoding="utf-8"))
        feature_id = str(base_registry["features"][0]["id"])
        t3_claim_id = str(base_registry["claims"][0]["id"])
        target_failure = f"features.{feature_id} targets T3 but has no linked claim at or above that tier"

        for malformed in ([123], [{"id": t3_claim_id}], 123, "bad"):
            with self.subTest(malformed=malformed):
                registry = deepcopy(base_registry)
                registry["features"][0]["claim_ids"] = malformed
                failures: list[str] = []
                validate_tiers(build_index(registry, []), failures)
                self.assertNotIn(target_failure, failures)

        for mixed_t3 in ([t3_claim_id, 123], [123, t3_claim_id]):
            with self.subTest(mixed_t3=mixed_t3):
                registry = deepcopy(base_registry)
                registry["features"][0]["claim_ids"] = mixed_t3
                failures = []
                validate_tiers(build_index(registry, []), failures)
                self.assertNotIn(target_failure, failures)

        low_claim = deepcopy(base_registry["claims"][0])
        low_claim["id"] = "clm:rfc.9000.connection-migration.t1"
        low_claim["tier"] = "T1"
        for mixed_low in ([low_claim["id"], 123], [123, low_claim["id"]]):
            with self.subTest(mixed_low=mixed_low):
                registry = deepcopy(base_registry)
                registry["claims"].append(deepcopy(low_claim))
                registry["features"][0]["claim_ids"] = mixed_low
                failures = []
                validate_tiers(build_index(registry, []), failures)
                self.assertIn(target_failure, failures)

    def test_malformed_feature_claim_ids_with_active_profile_and_lower_tier_claim(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))

        feature = registry["features"][0]
        feature_id = str(feature["id"])
        t3_claim = registry["claims"][0]
        t3_claim_id = str(t3_claim["id"])
        t3_claim["status"] = "evidenced"

        low_claim = deepcopy(t3_claim)
        low_claim_id = "clm:rfc.9000.connection-migration.t1"
        low_claim["id"] = low_claim_id
        low_claim["tier"] = "T1"
        low_claim["depends_on_claim_ids"] = []
        t3_claim["depends_on_claim_ids"] = [low_claim_id]
        registry["claims"].append(low_claim)
        registry["evidence"][0]["claim_ids"] = [t3_claim_id, low_claim_id]
        registry["tests"][0]["claim_ids"] = [t3_claim_id, low_claim_id]
        feature["claim_ids"] = [low_claim_id, t3_claim_id]

        registry["profiles"].append(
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
        path.write_text(stable_json_dumps(registry), encoding="utf-8")
        control = validate_registry(repo)
        self.assertTrue(control["passed"], control)
        control_index = build_index(registry, [])
        control_guard = evaluate_claim_guard(
            control_index["claims"][low_claim_id],
            control_index,
            record(registry["guard_policies"]),
        )
        self.assertTrue(control_guard["passed"], control_guard)

        for mixed_links in (
            [t3_claim_id, 123],
            [123, t3_claim_id],
            [low_claim_id, t3_claim_id, 123],
            [123, low_claim_id, t3_claim_id],
        ):
            with self.subTest(mixed_links=mixed_links):
                feature["claim_ids"] = mixed_links
                path.write_text(stable_json_dumps(registry), encoding="utf-8")
                report = validate_registry(repo)
                self.assertFalse(report["passed"])
                self.assertIn(f"features.{feature_id}.claim_ids must be a list of strings", report["failures"])
                self.assertIn(f"features.{feature_id}.claim_ids contains a non-normalized id 123", report["failures"])

                index = build_index(registry, [])
                guard = evaluate_claim_guard(
                    index["claims"][low_claim_id],
                    index,
                    record(registry["guard_policies"]),
                )
                self.assertFalse(guard["passed"])
                self.assertTrue(
                    any("below feature target tier" in failure for failure in strings(guard["failures"])),
                    guard["failures"],
                )

    def test_malformed_required_feature_links_preserve_validation_and_strict_guard(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        base_registry = json.loads(path.read_text(encoding="utf-8"))

        base_feature = base_registry["features"][0]
        base_feature_id = str(base_feature["id"])
        dependent_feature = deepcopy(base_feature)
        dependent_feature_id = "feat:rfc.9000.dependent"
        dependent_feature["id"] = dependent_feature_id
        dependent_feature["title"] = "Dependent feature"
        dependent_feature["implementation_status"] = "absent"
        dependent_feature["plan"] = {
            "horizon": "backlog",
            "slot": None,
            "target_claim_tier": None,
            "target_lifecycle_stage": "active",
            "out_of_bounds_disposition": None,
        }
        dependent_feature["claim_ids"] = []
        dependent_feature["test_ids"] = []
        dependent_feature["requires"] = [base_feature_id]
        base_registry["features"].append(dependent_feature)

        path.write_text(stable_json_dumps(base_registry), encoding="utf-8")
        control = validate_registry(repo)
        self.assertTrue(control["passed"], control)
        self.assertEqual(evaluate_required_feature_failures(dependent_feature_id, build_index(base_registry, [])), [])

        for field in ("claim_ids", "test_ids"):
            valid_id = str(base_feature[field][0])
            for malformed in ([{"id": valid_id}], 123, [valid_id, 123]):
                with self.subTest(field=field, malformed=malformed):
                    registry = deepcopy(base_registry)
                    registry["features"][0][field] = malformed
                    path.write_text(stable_json_dumps(registry), encoding="utf-8")
                    report = validate_registry(repo)
                    self.assertFalse(report["passed"])
                    self.assertIn(f"features.{base_feature_id}.{field} must be a list of strings", report["failures"])

        strict_registry = deepcopy(base_registry)
        valid_test_id = str(strict_registry["features"][0]["test_ids"][0])
        strict_registry["features"][0]["test_ids"] = [valid_test_id, 123]
        strict_failures = evaluate_required_feature_failures(dependent_feature_id, build_index(strict_registry, []))
        self.assertTrue(
            any("has no linked tests" in failure for failure in strict_failures),
            strict_failures,
        )
        diagnostic_failures = evaluate_required_feature_failures(
            dependent_feature_id,
            build_index(strict_registry, []),
            diagnostics_only=True,
        )
        self.assertFalse(
            any("has no linked tests" in failure for failure in diagnostic_failures),
            diagnostic_failures,
        )


if __name__ == "__main__":
    unittest.main()
