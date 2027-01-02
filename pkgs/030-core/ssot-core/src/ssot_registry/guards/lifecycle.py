from __future__ import annotations

from ssot_contracts.values import record

from ssot_registry.util.validation_links import diagnostic_link_ids


def evaluate_feature_lifecycle_transition_guard(
    registry: dict[str, object],
    index: dict[str, dict[str, dict[str, object]]],
    feature_id: str,
    target_stage: str,
    replacement_feature_ids: list[str] | None,
    note: str | None,
) -> dict[str, object]:
    failures: list[str] = []
    warnings: list[str] = []

    feature = index["features"].get(feature_id)
    if feature is None:
        return {
            "feature_id": feature_id,
            "passed": False,
            "failures": [f"Missing feature {feature_id}"],
            "warnings": [],
        }

    policies = record(registry.get("guard_policies", {}))
    lifecycle_policy = record(policies.get("lifecycle", {}))
    replacement_feature_ids = replacement_feature_ids or []

    if (target_stage in {"deprecated", "obsolete"} and lifecycle_policy.get("require_replacement_or_note_for_deprecation", True)) and (not replacement_feature_ids and not note):
        failures.append(
            f"Feature {feature_id} transition to {target_stage} requires replacement_feature_ids or a note"
        )

    active_boundary_id = record(registry.get("program", {})).get("active_boundary_id")
    active_boundary = index["boundaries"].get(active_boundary_id)
    active_feature_ids: set[str] = set()
    if active_boundary is not None:
        for field in ("feature_ids", "profile_ids"):
            value = active_boundary.get(field, [])
            if not isinstance(value, list) or any(not isinstance(member, str) for member in value):
                failures.append(f"Boundary {active_boundary['id']} {field} must be a list of strings")
        active_feature_ids = set(diagnostic_link_ids(active_boundary.get("feature_ids", [])))

    if (lifecycle_policy.get("forbid_obsolete_or_removed_in_active_boundary", True)) and (target_stage in {"obsolete", "removed"} and feature_id in active_feature_ids):
        failures.append(
            f"Feature {feature_id} cannot transition to {target_stage} while it remains in the active boundary"
        )

    if (target_stage == "removed" and lifecycle_policy.get("require_feature_absent_for_removed", True)) and (feature.get("implementation_status") != "absent"):
        failures.append(
            f"Feature {feature_id} cannot transition to removed unless implementation_status is absent"
        )

    return {
        "feature_id": feature_id,
        "passed": not failures,
        "failures": failures,
        "warnings": warnings,
    }
