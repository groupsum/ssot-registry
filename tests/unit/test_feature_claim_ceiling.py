from __future__ import annotations

import json
import unittest
from copy import deepcopy
from pathlib import Path

from ssot_contracts.values import record, records, strings
from ssot_registry.api.profile_eval import evaluate_feature_passing
from ssot_registry.api.validate import validate_registry_document
from ssot_registry.util.jsonio import stable_json_dumps
from ssot_registry.validators.identity import build_index

from tests.helpers import temp_repo_from_fixture


class FeatureClaimCeilingTests(unittest.TestCase):
    def _registry_with_t0_implemented_feature(self) -> tuple[Path, dict[str, object], str]:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        registry = json.loads((repo / ".ssot" / "registry.json").read_text(encoding="utf-8"))
        feature = registry["features"][0]
        claim = registry["claims"][0]
        evidence = registry["evidence"][0]
        feature["id"] = "feat:claim-ceiling.validation"
        feature["claim_ids"] = ["clm:claim-ceiling.validation.t0"]
        feature["test_ids"] = ["tst:pytest.rfc.9000.connection-migration"]
        record(feature["plan"])["target_claim_tier"] = None
        feature["implementation_status"] = "implemented"
        claim["id"] = "clm:claim-ceiling.validation.t0"
        claim["feature_ids"] = [feature["id"]]
        claim["tier"] = "T0"
        claim["status"] = "evidenced"
        claim["evidence_ids"] = [evidence["id"]]
        registry["tests"][0]["feature_ids"] = [feature["id"]]
        registry["tests"][0]["claim_ids"] = [claim["id"]]
        evidence["claim_ids"] = [claim["id"]]
        evidence["tier"] = "T0"
        evidence["status"] = "passed"
        (repo / ".ssot" / "registry.json").write_text(stable_json_dumps(registry), encoding="utf-8")
        return repo, registry, feature["id"]

    def _registry_with_tier_ladder_feature(self) -> tuple[Path, dict[str, object], str]:
        repo, registry, feature_id = self._registry_with_t0_implemented_feature()
        feature = records(registry["features"])[0]
        t0_claim = records(registry["claims"])[0]
        t0_test = records(registry["tests"])[0]
        t0_evidence = records(registry["evidence"])[0]

        feature["claim_ids"] = [
            "clm:claim-ceiling.validation.t0",
            "clm:claim-ceiling.validation.t1",
            "clm:claim-ceiling.validation.t2",
        ]
        record(feature["plan"])["target_claim_tier"] = "T2"
        feature["test_ids"] = [
            "tst:claim-ceiling.validation.t0",
            "tst:claim-ceiling.validation.t1",
            "tst:claim-ceiling.validation.t2",
        ]

        t0_test["id"] = "tst:claim-ceiling.validation.t0"
        t0_test["claim_ids"] = ["clm:claim-ceiling.validation.t0"]
        t0_test["evidence_ids"] = ["evd:claim-ceiling.validation.t0"]
        t0_evidence["id"] = "evd:claim-ceiling.validation.t0"
        t0_evidence["claim_ids"] = ["clm:claim-ceiling.validation.t0"]
        t0_evidence["test_ids"] = ["tst:claim-ceiling.validation.t0"]
        t0_claim["test_ids"] = ["tst:claim-ceiling.validation.t0"]
        t0_claim["evidence_ids"] = ["evd:claim-ceiling.validation.t0"]
        t0_claim["depends_on_claim_ids"] = []

        for tier in ("T1", "T2"):
            suffix = tier.lower()
            dependency_suffix = "t0" if tier == "T1" else "t1"
            claim_id = f"clm:claim-ceiling.validation.{suffix}"
            test_id = f"tst:claim-ceiling.validation.{suffix}"
            evidence_id = f"evd:claim-ceiling.validation.{suffix}"
            claim = deepcopy(t0_claim)
            test = deepcopy(t0_test)
            evidence = deepcopy(t0_evidence)
            claim["id"] = claim_id
            claim["tier"] = tier
            claim["test_ids"] = [test_id]
            claim["evidence_ids"] = [evidence_id]
            claim["depends_on_claim_ids"] = [f"clm:claim-ceiling.validation.{dependency_suffix}"]
            test["id"] = test_id
            test["claim_ids"] = [claim_id]
            test["evidence_ids"] = [evidence_id]
            evidence["id"] = evidence_id
            evidence["claim_ids"] = [claim_id]
            evidence["test_ids"] = [test_id]
            evidence["tier"] = tier
            records(registry["claims"]).append(claim)
            records(registry["tests"]).append(test)
            records(registry["evidence"]).append(evidence)

        for boundary in records(registry["boundaries"]):
            boundary["feature_ids"] = [
                feature_id if value == "feat:rfc.9000.connection-migration" else value
                for value in strings(boundary.get("feature_ids", []))
            ]
        for release in records(registry["releases"]):
            release["claim_ids"] = [
                "clm:claim-ceiling.validation.t2" if value == "clm:rfc.9000.connection-migration.t3" else value
                for value in strings(release.get("claim_ids", []))
            ]
            release["evidence_ids"] = [
                "evd:claim-ceiling.validation.t2" if value == "evd:t3.rfc.9000.connection-migration.bundle" else value
                for value in strings(release.get("evidence_ids", []))
            ]

        (repo / ".ssot" / "registry.json").write_text(stable_json_dumps(registry), encoding="utf-8")
        return repo, registry, feature_id

    def test_validation_rejects_implemented_feature_with_active_t0_claim(self) -> None:
        repo, registry, _feature_id = self._registry_with_t0_implemented_feature()

        report = validate_registry_document(registry, repo / ".ssot" / "registry.json", repo)

        self.assertFalse(report["passed"])
        self.assertTrue(
            any("active T0 claim" in failure for failure in report["failures"]),
            report["failures"],
        )

    def test_profile_feature_evaluation_rejects_t0_only_implementation_claim(self) -> None:
        _repo, registry, feature_id = self._registry_with_t0_implemented_feature()
        index = build_index(registry, [])

        result = evaluate_feature_passing(index["features"][feature_id], index, record(registry["guard_policies"]))

        self.assertFalse(result["passed"])
        self.assertTrue(any("active T0 claim" in failure for failure in strings(result["failures"])), result)

    def test_t0_t1_t2_claim_ladder_satisfies_implemented_feature(self) -> None:
        repo, registry, feature_id = self._registry_with_tier_ladder_feature()

        report = validate_registry_document(registry, repo / ".ssot" / "registry.json", repo)
        index = build_index(registry, [])
        result = evaluate_feature_passing(index["features"][feature_id], index, record(registry["guard_policies"]))

        self.assertTrue(report["passed"], report["failures"])
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["satisfying_claim_ids"], ["clm:claim-ceiling.validation.t2"])

    def test_validation_keeps_malformed_feature_claim_ids_visible_without_crash(self) -> None:
        repo, base_registry, feature_id = self._registry_with_t0_implemented_feature()
        t0_claim_id = "clm:claim-ceiling.validation.t0"
        expected_ceiling = f"features.{feature_id} is capped below implemented by active T0 claim {t0_claim_id}"

        cases: tuple[tuple[object, bool], ...] = (
            ([123], False),
            ([{"id": t0_claim_id}], False),
            ([t0_claim_id, 123], True),
            (123, False),
            ("bad", False),
        )
        for links, expects_ceiling in cases:
            with self.subTest(links=links):
                registry = deepcopy(base_registry)
                records(registry["features"])[0]["claim_ids"] = links
                report = validate_registry_document(registry, repo / ".ssot" / "registry.json", repo)
                failures = strings(report["failures"])
                self.assertFalse(report["passed"])
                self.assertIn(f"features.{feature_id}.claim_ids must be a list of strings", failures)
                if expects_ceiling:
                    self.assertIn(expected_ceiling, failures)
                else:
                    self.assertFalse(
                        any("capped below implemented" in failure for failure in failures),
                        failures,
                    )

    def test_profile_feature_evaluation_fails_closed_on_malformed_claim_ids(self) -> None:
        _repo, base_t0_registry, feature_id = self._registry_with_t0_implemented_feature()
        t0_claim_id = "clm:claim-ceiling.validation.t0"

        control_t0_index = build_index(base_t0_registry, [])
        control_t0 = evaluate_feature_passing(
            control_t0_index["features"][feature_id],
            control_t0_index,
            record(base_t0_registry["guard_policies"]),
        )
        self.assertFalse(control_t0["passed"])
        self.assertTrue(
            any("active T0 claim" in failure for failure in strings(control_t0["failures"])),
            control_t0,
        )

        for malformed in ([t0_claim_id, 123], [123, t0_claim_id], [{"id": t0_claim_id}], "bad", 123):
            with self.subTest(t0_malformed=malformed):
                registry = deepcopy(base_t0_registry)
                records(registry["features"])[0]["claim_ids"] = malformed
                index = build_index(registry, [])
                result = evaluate_feature_passing(
                    index["features"][feature_id],
                    index,
                    record(registry["guard_policies"]),
                )
                self.assertFalse(result["passed"], result)

        _ladder_repo, base_ladder_registry, ladder_feature_id = self._registry_with_tier_ladder_feature()
        valid_ladder_index = build_index(base_ladder_registry, [])
        valid_ladder = evaluate_feature_passing(
            valid_ladder_index["features"][ladder_feature_id],
            valid_ladder_index,
            record(base_ladder_registry["guard_policies"]),
        )
        self.assertTrue(valid_ladder["passed"], valid_ladder)
        self.assertEqual(valid_ladder["satisfying_claim_ids"], ["clm:claim-ceiling.validation.t2"])

        mixed_ladder_cases: tuple[list[object], ...] = (
            ["clm:claim-ceiling.validation.t2", 123],
            [123, "clm:claim-ceiling.validation.t2"],
            ["clm:claim-ceiling.validation.t2", {"id": "clm:claim-ceiling.validation.t2"}],
        )
        for mixed in mixed_ladder_cases:
            with self.subTest(ladder_mixed=mixed):
                registry = deepcopy(base_ladder_registry)
                records(registry["features"])[0]["claim_ids"] = mixed
                index = build_index(registry, [])
                result = evaluate_feature_passing(
                    index["features"][ladder_feature_id],
                    index,
                    record(registry["guard_policies"]),
                )
                self.assertFalse(result["passed"], result)
                self.assertEqual(result["satisfying_claim_ids"], [])


if __name__ == "__main__":
    unittest.main()
