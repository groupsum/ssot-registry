from __future__ import annotations

from ssot_contracts.values import record, string

from ssot_registry.guards.feature_claims import feature_claim_ceiling_failures
from ssot_registry.model.enums import CLAIM_STATUS_RANK, CLAIM_TIER_RANK
from ssot_registry.util.validation_links import diagnostic_link_ids


def validate_tiers(index: dict[str, dict[str, dict[str, object]]], failures: list[str]) -> None:
    for feature_id, feature in index["features"].items():
        if feature.get("implementation_status") == "implemented":
            # Structure validation already reports malformed links. Retain usable
            # lineage here to avoid a second, misleading ceiling diagnostic.
            failures.extend(feature_claim_ceiling_failures(
                feature, index, require_evidenced_status=False, diagnostics_only=True,
            ))
        target_tier = record(feature.get("plan", {})).get("target_claim_tier")
        if target_tier is None:
            continue
        linked_claims = [
            index["claims"][claim_id]
            for claim_id in diagnostic_link_ids(feature.get("claim_ids", []))
            if claim_id in index["claims"]
        ]
        if not linked_claims:
            continue
        if not any(CLAIM_TIER_RANK[string(claim["tier"])] >= CLAIM_TIER_RANK[string(target_tier)] for claim in linked_claims):
            failures.append(
                f"features.{feature_id} targets {target_tier} but has no linked claim at or above that tier"
            )

    for claim_id, claim in index["claims"].items():
        # Structure and reference validation already report malformed links.
        # Only existing string IDs can satisfy the evidence tier requirement.
        linked_evidence = [
            index["evidence"][evidence_id]
            for evidence_id in diagnostic_link_ids(claim.get("evidence_ids", []))
            if evidence_id in index["evidence"]
        ]
        if CLAIM_STATUS_RANK.get(claim.get("status"), -999) >= CLAIM_STATUS_RANK["evidenced"]:
            if not linked_evidence:
                failures.append(f"claims.{claim_id} is evidenced or higher but has no linked evidence")
            if not any(
                evidence.get("status") == "passed" and CLAIM_TIER_RANK[string(evidence["tier"])] >= CLAIM_TIER_RANK[string(claim["tier"])]
                for evidence in linked_evidence
            ):
                failures.append(
                    f"claims.{claim_id} is evidenced or higher but lacks passed evidence at or above claim tier {claim['tier']}"
                )
