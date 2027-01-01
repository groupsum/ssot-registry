from __future__ import annotations

import unittest
from pathlib import Path

from ssot_contracts.values import record, records, strings
from ssot_registry.api.profile_eval import evaluate_profile
from ssot_registry.api.profile_resolution import resolve_boundary_feature_ids
from ssot_registry.api.validate import validate_registry_document
from ssot_registry.guards.certification import evaluate_release_certification_guard
from ssot_registry.validators.identity import build_index

from tests.helpers import temp_repo_from_fixture


class ProfileEvaluationTests(unittest.TestCase):
    def _load_registry(self) -> tuple[Path, dict[str, object]]:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        import json

        registry = json.loads((repo / ".ssot" / "registry.json").read_text(encoding="utf-8"))
        return repo, registry

    def test_profile_passes_when_all_features_have_satisfying_claims(self) -> None:
        repo, registry = self._load_registry()
        records(registry["profiles"]).append(
            {
                "id": "prf:http3-core",
                "title": "HTTP3 core",
                "description": "bundle",
                "status": "active",
                "kind": "capability",
                "feature_ids": ["feat:rfc.9000.connection-migration"],
                "profile_ids": [],
                "claim_tier": "T3",
                "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
            }
        )
        index = build_index(registry, [])
        result = evaluate_profile(index["profiles"]["prf:http3-core"], index, record(registry["guard_policies"]))
        self.assertTrue(result["passed"], result)
        self.assertIn("feat:rfc.9000.connection-migration", strings(result["resolved_feature_ids"]))
        self.assertTrue(validate_registry_document(registry, repo / ".ssot" / "registry.json", repo)["passed"])

    def test_certification_rejects_mixed_claim_links_even_when_coverage_exists(self) -> None:
        _, registry = self._load_registry()
        claim = records(registry["claims"])[0]
        release_id = str(records(registry["releases"])[0]["id"])
        index = build_index(registry, [])
        control = evaluate_release_certification_guard(registry, index, release_id)
        self.assertTrue(control["passed"], control)
        claim["feature_ids"] = [*strings(claim["feature_ids"]), 123]
        report = evaluate_release_certification_guard(registry, build_index(registry, []), release_id)
        self.assertFalse(report["passed"])
        self.assertIn(
            f"Claim {claim['id']} has a malformed feature link 123; expected a feature ID string",
            strings(report["failures"]),
        )

    def test_profile_fails_when_claim_has_malformed_feature_link(self) -> None:
        _, registry = self._load_registry()
        claim = records(registry["claims"])[0]
        claim["feature_ids"] = [123]
        profile: dict[str, object] = {
            "id": "prf:http3-core",
            "title": "HTTP3 core",
            "description": "bundle",
            "status": "active",
            "kind": "capability",
            "feature_ids": ["feat:rfc.9000.connection-migration"],
            "profile_ids": [],
            "claim_tier": "T3",
            "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
        }
        records(registry["profiles"]).append(profile)
        index = build_index(registry, [])
        result = evaluate_profile(profile, index, record(registry["guard_policies"]))
        self.assertFalse(result["passed"], result)
        self.assertTrue(
            any(f"Claim {claim['id']} does not pass claim guard" in failure for failure in strings(result["failures"])),
            result["failures"],
        )

    def test_profile_fails_when_feature_target_claim_tier_not_met(self) -> None:
        _repo, registry = self._load_registry()
        records(registry["claims"])[0]["tier"] = "T1"
        profile: dict[str, object] = {
            "id": "prf:targeted",
            "title": "Targeted",
            "description": "targeted",
            "status": "active",
            "kind": "capability",
            "feature_ids": ["feat:rfc.9000.connection-migration"],
            "profile_ids": [],
            "claim_tier": "T3",
            "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
        }
        records(registry["profiles"]).append(profile)
        index = build_index(registry, [])
        result = evaluate_profile(profile, index, record(registry["guard_policies"]))
        self.assertFalse(result["passed"])
        self.assertTrue(any("tier" in failure.lower() for failure in strings(result["failures"])))

    def test_profile_claim_tier_applies_when_feature_has_no_target(self) -> None:
        _repo, registry = self._load_registry()
        record(records(registry["features"])[0]["plan"])["target_claim_tier"] = None
        records(registry["claims"])[0]["tier"] = "T1"
        profile: dict[str, object] = {
            "id": "prf:fallback-tier",
            "title": "Fallback",
            "description": "fallback",
            "status": "active",
            "kind": "capability",
            "feature_ids": ["feat:rfc.9000.connection-migration"],
            "profile_ids": [],
            "claim_tier": "T2",
            "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
        }
        records(registry["profiles"]).append(profile)
        index = build_index(registry, [])
        result = evaluate_profile(profile, index, record(registry["guard_policies"]))
        self.assertFalse(result["passed"])
        self.assertTrue(any("T2" in failure for failure in strings(result["failures"])))

    def test_nested_profile_cycle_is_reported(self) -> None:
        _repo, registry = self._load_registry()
        records(registry["profiles"]).extend(
            [
                {
                    "id": "prf:a",
                    "title": "A",
                    "description": "A",
                    "status": "active",
                    "kind": "capability",
                    "feature_ids": [],
                    "profile_ids": ["prf:b"],
                    "claim_tier": None,
                    "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
                },
                {
                    "id": "prf:b",
                    "title": "B",
                    "description": "B",
                    "status": "active",
                    "kind": "capability",
                    "feature_ids": [],
                    "profile_ids": ["prf:a"],
                    "claim_tier": None,
                    "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
                },
            ]
        )
        index = build_index(registry, [])
        result = evaluate_profile(index["profiles"]["prf:a"], index, record(registry["guard_policies"]))
        self.assertFalse(result["passed"])
        self.assertTrue(any("cycle" in failure.lower() for failure in strings(result["failures"])))

    def test_boundary_profile_resolution_includes_transitive_features(self) -> None:
        _repo, registry = self._load_registry()
        records(registry["features"]).append(
            {
                "id": "feat:extra",
                "title": "extra",
                "description": "extra",
                "implementation_status": "implemented",
                "lifecycle": {"stage": "active", "replacement_feature_ids": [], "note": None},
                "plan": {"horizon": "current", "slot": None, "target_claim_tier": "T3", "target_lifecycle_stage": "active"},
                "spec_ids": [],
                "claim_ids": ["clm:rfc.9000.connection-migration.t3"],
                "test_ids": ["tst:pytest.rfc.9000.connection-migration"],
                "requires": [],
            }
        )
        records(registry["profiles"]).extend(
            [
                {
                    "id": "prf:child",
                    "title": "Child",
                    "description": "child",
                    "status": "active",
                    "kind": "capability",
                    "feature_ids": ["feat:extra"],
                    "profile_ids": [],
                    "claim_tier": "T3",
                    "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
                },
                {
                    "id": "prf:parent",
                    "title": "Parent",
                    "description": "parent",
                    "status": "active",
                    "kind": "capability",
                    "feature_ids": ["feat:rfc.9000.connection-migration"],
                    "profile_ids": ["prf:child"],
                    "claim_tier": "T3",
                    "evaluation": {"mode": "all_features_must_pass", "allow_feature_override_tier": True},
                },
            ]
        )
        boundary: dict[str, object] = {"id": "bnd:x", "feature_ids": [], "profile_ids": ["prf:parent"]}
        index = build_index(registry, [])
        resolved = resolve_boundary_feature_ids(boundary, index)
        self.assertEqual(resolved, ["feat:rfc.9000.connection-migration", "feat:extra"])


if __name__ == "__main__":
    unittest.main()
