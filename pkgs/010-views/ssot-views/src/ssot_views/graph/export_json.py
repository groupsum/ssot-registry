from __future__ import annotations

from collections.abc import Mapping

from ssot_contracts.generated.python.enums import GRAPH_NODE_KIND
from ssot_contracts.values import records, string, strings


def build_graph_json(registry: Mapping[str, object]) -> dict[str, list[dict[str, str]]]:
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []

    for section, kind in GRAPH_NODE_KIND.items():
        for row in records(registry.get(section, [])):
            node = {"id": string(row["id"]), "kind": kind}
            if row.get("title"):
                node["title"] = string(row["title"])
            nodes.append(node)

    for boundary in records(registry.get("boundaries", [])):
        for feature_id in strings(boundary.get("feature_ids", [])):
            edges.append({"type": "SCOPES", "from": string(boundary["id"]), "to": feature_id})
        for profile_id in strings(boundary.get("profile_ids", [])):
            edges.append({"type": "SCOPES_PROFILE", "from": string(boundary["id"]), "to": profile_id})

    for profile in records(registry.get("profiles", [])):
        for feature_id in strings(profile.get("feature_ids", [])):
            edges.append({"type": "BUNDLES", "from": string(profile["id"]), "to": feature_id})
        for nested_profile_id in strings(profile.get("profile_ids", [])):
            edges.append({"type": "COMPOSES", "from": string(profile["id"]), "to": nested_profile_id})

    for release in records(registry.get("releases", [])):
        boundary_ids = release.get("boundary_ids") or [release["boundary_id"]]
        for boundary_id in dict.fromkeys(strings(boundary_ids)):
            edges.append({"type": "USES_BOUNDARY", "from": string(release["id"]), "to": boundary_id})
        for claim_id in strings(release.get("claim_ids", [])):
            edges.append({"type": "PUBLISHES", "from": string(release["id"]), "to": claim_id})
        for evidence_id in strings(release.get("evidence_ids", [])):
            edges.append({"type": "INCLUDES", "from": string(release["id"]), "to": evidence_id})

    for feature in records(registry.get("features", [])):
        for parent_feature_id in strings(feature.get("parent_feature_ids", [])):
            edges.append({"type": "CONTAINS", "from": parent_feature_id, "to": string(feature["id"])})
        for spec_id in strings(feature.get("spec_ids", [])):
            edges.append({"type": "SPECIFIED_BY", "from": string(feature["id"]), "to": spec_id})
        for required_feature_id in strings(feature.get("requires", [])):
            edges.append({"type": "REQUIRES", "from": string(feature["id"]), "to": required_feature_id})
        for test_id in strings(feature.get("test_ids", [])):
            edges.append({"type": "COVERED_BY", "from": string(feature["id"]), "to": test_id})

    spec_lookup = {string(spec["id"]): spec for spec in records(registry.get("specs", []))}
    for spec in records(registry.get("specs", [])):
        for adr_id in strings(spec.get("adr_ids", [])):
            edges.append({"type": "DECIDED_BY", "from": string(spec["id"]), "to": adr_id})

    for feature in records(registry.get("features", [])):
        derived_adr_ids: set[str] = set()
        for spec_id in strings(feature.get("spec_ids", [])):
            spec = spec_lookup.get(spec_id)
            if spec is None:
                continue
            derived_adr_ids.update(strings(spec.get("adr_ids", [])))
        for adr_id in sorted(derived_adr_ids):
            edges.append({"type": "DECIDED_BY", "from": string(feature["id"]), "to": adr_id})

    for claim in records(registry.get("claims", [])):
        for feature_id in strings(claim.get("feature_ids", [])):
            edges.append({"type": "ASSERTS", "from": string(claim["id"]), "to": feature_id})

    for evidence in records(registry.get("evidence", [])):
        for test_id in strings(evidence.get("test_ids", [])):
            edges.append({"type": "PRODUCES", "from": test_id, "to": string(evidence["id"])})
        for claim_id in strings(evidence.get("claim_ids", [])):
            edges.append({"type": "SUPPORTS", "from": string(evidence["id"]), "to": claim_id})

    for issue in records(registry.get("issues", [])):
        for section_key in ("feature_ids", "claim_ids", "test_ids", "evidence_ids", "risk_ids"):
            for target_id in strings(issue.get(section_key, [])):
                edges.append({"type": "AFFECTS", "from": string(issue["id"]), "to": target_id})

    for risk in records(registry.get("risks", [])):
        for section_key in ("feature_ids", "claim_ids", "test_ids", "evidence_ids", "issue_ids"):
            for target_id in strings(risk.get(section_key, [])):
                edges.append({"type": "AFFECTS", "from": string(risk["id"]), "to": target_id})

    return {
        "nodes": nodes,
        "edges": edges,
    }
