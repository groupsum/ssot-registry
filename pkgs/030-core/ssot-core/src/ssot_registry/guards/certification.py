from __future__ import annotations

from ssot_contracts.values import record, string, strings

from ssot_registry.api.profile_resolution import resolve_boundary_feature_ids
from ssot_registry.guards.claim_closure import evaluate_claim_guard, split_feature_links
from ssot_registry.model.enums import CLAIM_TIER_RANK


def release_boundary_ids(release: dict[str, object]) -> list[str]:
    boundary_ids = release.get("boundary_ids")
    if isinstance(boundary_ids, list) and boundary_ids:
        return list(dict.fromkeys(str(boundary_id) for boundary_id in boundary_ids))
    boundary_id = release.get("boundary_id")
    return [str(boundary_id)] if isinstance(boundary_id, str) else []


def evaluate_release_certification_guard(
    registry: dict[str, object],
    index: dict[str, dict[str, dict[str, object]]],
    release_id: str,
) -> dict[str, object]:
    failures: list[str] = []
    warnings: list[str] = []

    release = index["releases"].get(release_id)
    if release is None:
        return {
            "release_id": release_id,
            "passed": False,
            "failures": [f"Missing release {release_id}"],
            "warnings": [],
            "claims": [],
            "evidence": [],
        }

    boundary_ids = release_boundary_ids(release)
    boundaries = [index["boundaries"].get(boundary_id) for boundary_id in boundary_ids]
    missing_boundary_ids = [boundary_id for boundary_id, boundary in zip(boundary_ids, boundaries) if boundary is None]
    if missing_boundary_ids:
        failures.extend(f"Release {release_id} references missing boundary {boundary_id}" for boundary_id in missing_boundary_ids)
        return {
            "release_id": release_id,
            "passed": False,
            "failures": failures,
            "warnings": warnings,
            "claims": [],
            "evidence": [],
        }

    resolved_boundaries = [boundary for boundary in boundaries if boundary is not None]
    policies = record(registry.get("guard_policies", {}))
    certification_policy = record(policies.get("certification", {}))
    if (certification_policy.get("require_release_status_draft_or_candidate", True)) and (release.get("status") not in {"draft", "candidate"}):
        failures.append(
            f"Release {release_id} must be draft or candidate before certification; current status is {release.get('status')}"
        )

    require_frozen_boundary = bool(certification_policy.get("require_frozen_boundary", True))
    for boundary in resolved_boundaries:
        if require_frozen_boundary and not boundary.get("frozen", False):
            failures.append(f"Boundary {boundary['id']} is not frozen")

    boundary_feature_ids = sorted(
        {
            feature_id
            for boundary in resolved_boundaries
            for feature_id in resolve_boundary_feature_ids(boundary, index)
        }
    )
    if certification_policy.get("require_boundary_features_current_or_explicit", True):
        for feature_id in boundary_feature_ids:
            feature = index["features"].get(feature_id)
            if feature is None:
                continue
            if record(feature.get("plan", {})).get("horizon") not in {"current", "explicit"}:
                failures.append(
                    f"Release {release_id} contains boundary feature {feature_id} that is not current or explicit"
                )

    release_claims = [index["claims"][claim_id] for claim_id in strings(release.get("claim_ids", [])) if claim_id in index["claims"]]
    boundary_profiles = [
        index["profiles"][profile_id]
        for boundary in resolved_boundaries
        for profile_id in strings(boundary.get("profile_ids", []))
        if profile_id in index["profiles"]
    ]
    from ssot_registry.api.profile_eval import evaluate_profile

    profile_reports = [evaluate_profile(profile, index, policies) for profile in boundary_profiles]
    claim_reports = [evaluate_claim_guard(claim, index, policies) for claim in release_claims]
    for report in claim_reports:
        failures.extend(strings(report["failures"]))

    if certification_policy.get("require_release_claim_coverage_for_boundary_features", True):
        for feature_id in boundary_feature_ids:
            covering_claims = [claim for claim in release_claims if feature_id in split_feature_links(claim.get("feature_ids", []))[0]]
            if not covering_claims:
                failures.append(f"Release {release_id} has no claim coverage for boundary feature {feature_id}")

    if certification_policy.get("require_release_evidence_coverage_for_claims", True):
        release_evidence_ids = set(strings(release.get("evidence_ids", [])))
        release_evidence = [
            index["evidence"][evidence_id]
            for evidence_id in release_evidence_ids
            if evidence_id in index["evidence"]
        ]
        for claim in release_claims:
            claim_id = claim["id"]
            covering_evidence = [
                evidence
                for evidence in release_evidence
                if claim_id in strings(evidence.get("claim_ids", []))
                or evidence.get("id") in strings(claim.get("evidence_ids", []))
            ]
            if not covering_evidence:
                failures.append(f"Release {release_id} has no evidence coverage for claim {claim_id}")

    if certification_policy.get("require_feature_target_tiers_met", True):
        for feature_id in boundary_feature_ids:
            feature = index["features"].get(feature_id)
            if feature is None:
                continue
            target_tier = record(feature.get("plan", {})).get("target_claim_tier")
            if target_tier is None:
                continue
            covering_claims = [claim for claim in release_claims if feature_id in split_feature_links(claim.get("feature_ids", []))[0]]
            if not covering_claims:
                continue
            if not any(CLAIM_TIER_RANK[string(claim["tier"])] >= CLAIM_TIER_RANK[string(target_tier)] for claim in covering_claims):
                failures.append(
                    f"Feature {feature_id} targets {target_tier}, but release {release_id} has no covering claim at or above that tier"
                )

    evidence_reports: list[dict[str, object]] = []
    seen_evidence_ids: set[str] = set(strings(release.get("evidence_ids", [])))
    for claim in release_claims:
        seen_evidence_ids.update(strings(claim.get("evidence_ids", [])))
    for evidence_id in sorted(seen_evidence_ids):
        evidence = index["evidence"].get(evidence_id)
        if evidence is None:
            failures.append(f"Release {release_id} references missing evidence {evidence_id}")
            continue
        linked_tests = [index["tests"][test_id] for test_id in strings(evidence.get("test_ids", [])) if test_id in index["tests"]]
        evidence_failures: list[str] = []
        if evidence.get("status") != "passed":
            evidence_failures.append(f"Evidence {evidence_id} status is {evidence.get('status')}, expected passed")
        if not all(test.get("status") == "passing" for test in linked_tests):
            evidence_failures.append(f"Evidence {evidence_id} has non-passing linked tests")
        evidence_reports.append(
            {
                "evidence_id": evidence_id,
                "passed": not evidence_failures,
                "failures": evidence_failures,
            }
        )
        failures.extend(evidence_failures)

    if certification_policy.get("forbid_open_release_blocking_issues", True):
        for issue in index["issues"].values():
            if not issue.get("release_blocking"):
                continue
            if issue.get("status") in {"open", "in_progress", "blocked"} and (
                set(strings(issue.get("feature_ids", []))) & set(boundary_feature_ids)
            ):
                failures.append(f"Release-blocking issue remains open for boundary scope: {issue['id']}")

    if certification_policy.get("forbid_active_release_blocking_risks", True):
        for risk in index["risks"].values():
            if not risk.get("release_blocking"):
                continue
            if risk.get("status") == "active" and (set(strings(risk.get("feature_ids", []))) & set(boundary_feature_ids)):
                failures.append(f"Release-blocking risk remains active for boundary scope: {risk['id']}")

    return {
        "release_id": release_id,
        "passed": not failures,
        "failures": sorted(set(failures)),
        "warnings": warnings,
        "claims": claim_reports,
        "evidence": evidence_reports,
        "profiles": profile_reports,
        "boundary": {
            "id": boundary_ids[0] if boundary_ids else None,
            "ids": boundary_ids,
            "profile_ids": sorted({profile_id for boundary in resolved_boundaries for profile_id in strings(boundary.get("profile_ids", []))}),
            "resolved_feature_ids": boundary_feature_ids,
        },
        "summary": {
            "boundary_id": boundary_ids[0] if boundary_ids else None,
            "boundary_ids": boundary_ids,
            "boundary_feature_count": len(boundary_feature_ids),
            "boundary_profile_count": len({profile_id for boundary in resolved_boundaries for profile_id in strings(boundary.get("profile_ids", []))}),
            "release_claim_count": len(release_claims),
            "release_evidence_count": len(evidence_reports),
        },
    }
