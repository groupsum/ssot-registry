from __future__ import annotations

from copy import deepcopy

from ssot_contracts.values import record, strings

from ssot_registry.guards.certification import evaluate_release_certification_guard


def evaluate_release_publication_guard(
    registry: dict[str, object],
    index: dict[str, dict[str, dict[str, object]]],
    release_id: str,
) -> dict[str, object]:
    certification_registry = deepcopy(registry)
    policies = record(certification_registry.setdefault("guard_policies", {}))
    certification_policy = record(policies.setdefault("certification", {}))
    certification_policy["require_release_status_draft_or_candidate"] = False
    certification = evaluate_release_certification_guard(certification_registry, index, release_id)
    failures = list(strings(certification["failures"]))

    release = index["releases"].get(release_id)
    if release is None:
        return {
            "release_id": release_id,
            "passed": False,
            "failures": [f"Missing release {release_id}"],
            "warnings": [],
        }

    publication_policy = record(policies.get("publication", {}))
    if (publication_policy.get("require_release_status_promoted", True)) and (release.get("status") != "promoted"):
        failures.append(
            f"Release {release_id} must be promoted before publication; current status is {release.get('status')}"
        )

    return {
        "release_id": release_id,
        "passed": not failures,
        "failures": sorted(set(failures)),
        "warnings": certification["warnings"],
    }
