from __future__ import annotations

import unittest
from copy import deepcopy

from ssot_contracts.values import strings

from ssot_registry.api.profile_resolution import resolve_boundary_feature_ids
from ssot_registry.guards.lifecycle import evaluate_feature_lifecycle_transition_guard
from ssot_registry.validators.bounds import validate_out_of_bounds_disposition
from ssot_registry.validators.coverage import validate_coverage
from ssot_registry.validators.lifecycle import validate_lifecycle_semantics


class BoundaryMemberValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.feature: dict[str, object] = {
            "id": "feat:one",
            "implementation_status": "absent",
            "lifecycle": {"stage": "obsolete", "note": "Replaced"},
            "plan": {"horizon": "out_of_bounds"},
        }
        self.boundary: dict[str, object] = {
            "id": "bnd:one",
            "feature_ids": [123, "feat:one", "feat:one"],
            "profile_ids": [],
        }
        self.index: dict[str, dict[str, dict[str, object]]] = {
            "features": {"feat:one": self.feature, "feat:two": {"id": "feat:two"}},
            "profiles": {},
            "boundaries": {"bnd:one": self.boundary},
            "claims": {},
            "tests": {},
            "evidence": {},
            "issues": {},
            "risks": {},
            "releases": {},
        }
        self.registry: dict[str, object] = {"program": {"active_boundary_id": "bnd:one"}}

    def test_resolves_real_boundary_members_in_order_without_duplicates(self) -> None:
        self.index["profiles"]["prf:one"] = {
            "feature_ids": ["feat:two", "feat:one"],
            "profile_ids": [],
        }
        self.boundary["profile_ids"] = [None, "prf:one", "prf:one"]
        original = deepcopy(self.index)
        result = resolve_boundary_feature_ids(
            self.boundary, self.index, tolerate_malformed_boundary=True
        )
        self.assertEqual(result, ["feat:one", "feat:two"])
        self.assertEqual(self.index, original)

    def test_strict_resolution_remains_strict_for_other_callers(self) -> None:
        with self.assertRaises(TypeError):
            resolve_boundary_feature_ids(self.boundary, self.index)
        self.boundary["feature_ids"] = ["feat:one"]
        self.assertEqual(resolve_boundary_feature_ids(self.boundary, self.index), ["feat:one"])

    def test_coverage_keeps_real_members_and_reports_uncovered_feature(self) -> None:
        self.index["releases"]["rel:one"] = {
            "boundary_id": "bnd:one",
            "claim_ids": [],
        }
        self.boundary["profile_ids"] = [123]
        failures: list[str] = []
        validate_coverage(self.index, failures, [])
        self.assertIn("releases.rel:one has no claim coverage for boundary feature feat:one", failures)
        self.assertFalse(any("boundary feature 123" in message for message in failures))

    def test_lifecycle_and_bounds_keep_real_members_without_releases(self) -> None:
        failures: list[str] = []
        validate_lifecycle_semantics(self.registry, self.index, failures, [])
        validate_out_of_bounds_disposition(self.registry, self.index, failures, [])
        self.assertIn("features.feat:one is obsolete but is still present in the active boundary", failures)
        self.assertIn("features.feat:one is out_of_bounds but is still present in the active boundary", failures)

    def test_transition_guard_fails_closed_and_keeps_conflict(self) -> None:
        self.boundary["profile_ids"] = [123]
        original = deepcopy(self.index)
        report = evaluate_feature_lifecycle_transition_guard(
            self.registry, self.index, "feat:one", "removed", None, None
        )
        self.assertFalse(report["passed"])
        self.assertIn("Boundary bnd:one feature_ids must be a list of strings", strings(report["failures"]))
        self.assertIn("Boundary bnd:one profile_ids must be a list of strings", strings(report["failures"]))
        self.assertIn("Feature feat:one cannot transition to removed while it remains in the active boundary", strings(report["failures"]))
        self.assertEqual(self.index, original)

    def test_transition_guard_does_not_allow_malformed_scope_as_empty(self) -> None:
        self.boundary["feature_ids"] = [123]
        report = evaluate_feature_lifecycle_transition_guard(
            self.registry, self.index, "feat:one", "removed", None, None
        )
        self.assertFalse(report["passed"])
        self.boundary["feature_ids"] = []
        report = evaluate_feature_lifecycle_transition_guard(
            self.registry, self.index, "feat:one", "removed", None, None
        )
        self.assertTrue(report["passed"])
