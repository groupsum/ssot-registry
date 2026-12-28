from __future__ import annotations

from collections.abc import Mapping

from ssot_contracts.generated.python.enums import GRAPH_NODE_KIND


def _type_name(value: object) -> str:
    return type(value).__name__


def _malformed_input(location: str, expected: str, actual: str) -> ValueError:
    return ValueError(f"Malformed graph input at {location}: expected {expected}, got {actual}")


def _section_rows(registry: Mapping[str, object], section: str) -> list[dict[str, object]]:
    if section not in registry:
        return []
    value = registry[section]
    if not isinstance(value, list):
        raise _malformed_input(section, "list of JSON objects", _type_name(value))
    rows: list[dict[str, object]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise _malformed_input(f"{section}[{index}]", "JSON object with string keys", _type_name(item))
        if not all(isinstance(key, str) for key in item):
            raise _malformed_input(f"{section}[{index}]", "JSON object with string keys", "dict with non-string key")
        rows.append(item)
    return rows


def _row_label(section: str, index: int, row: dict[str, object]) -> str:
    row_id = row.get("id")
    if isinstance(row_id, str) and row_id:
        return f"{section}[{row_id}]"
    return f"{section}[{index}]"


def _row_id(section: str, index: int, row: dict[str, object]) -> str:
    location = f"{section}[{index}].id"
    if "id" not in row:
        raise _malformed_input(location, "string", "missing field")
    value = row["id"]
    if not isinstance(value, str):
        raise _malformed_input(location, "string", _type_name(value))
    return value


def _optional_title(row_label: str, row: dict[str, object]) -> str | None:
    if "title" not in row or row["title"] is None:
        return None
    value = row["title"]
    if not isinstance(value, str):
        raise _malformed_input(f"{row_label}.title", "string", _type_name(value))
    return value or None


def _string_list_field(row_label: str, row: dict[str, object], field: str) -> list[str]:
    if field not in row:
        return []
    value = row[field]
    location = f"{row_label}.{field}"
    if not isinstance(value, list):
        raise _malformed_input(location, "list of strings", _type_name(value))
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            raise _malformed_input(f"{location}[{index}]", "string", _type_name(item))
        result.append(item)
    return result


def _release_boundary_ids(row_label: str, release: dict[str, object]) -> list[str]:
    if "boundary_ids" in release and release["boundary_ids"] is not None:
        boundary_ids = _string_list_field(row_label, release, "boundary_ids")
        if boundary_ids:
            return list(dict.fromkeys(boundary_ids))
    location = f"{row_label}.boundary_id"
    if "boundary_id" not in release:
        raise _malformed_input(location, "string", "missing field")
    boundary_id = release["boundary_id"]
    if not isinstance(boundary_id, str):
        raise _malformed_input(location, "string", _type_name(boundary_id))
    return [boundary_id]


def build_graph_json(registry: Mapping[str, object]) -> dict[str, list[dict[str, str]]]:
    if not isinstance(registry, Mapping):
        raise _malformed_input("registry", "JSON object with string keys", _type_name(registry))
    if not all(isinstance(key, str) for key in registry):
        raise _malformed_input("registry", "JSON object with string keys", "mapping with non-string key")
    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    rows_by_section: dict[str, list[dict[str, object]]] = {}

    def _rows(section: str) -> list[dict[str, object]]:
        if section not in rows_by_section:
            rows_by_section[section] = _section_rows(registry, section)
        return rows_by_section[section]

    for section, kind in GRAPH_NODE_KIND.items():
        for index, row in enumerate(_rows(section)):
            row_id = _row_id(section, index, row)
            row_label = _row_label(section, index, row)
            node = {"id": row_id, "kind": kind}
            title = _optional_title(row_label, row)
            if title is not None:
                node["title"] = title
            nodes.append(node)

    for index, boundary in enumerate(_rows("boundaries")):
        boundary_id = _row_id("boundaries", index, boundary)
        boundary_label = _row_label("boundaries", index, boundary)
        for feature_id in _string_list_field(boundary_label, boundary, "feature_ids"):
            edges.append({"type": "SCOPES", "from": boundary_id, "to": feature_id})
        for profile_id in _string_list_field(boundary_label, boundary, "profile_ids"):
            edges.append({"type": "SCOPES_PROFILE", "from": boundary_id, "to": profile_id})

    for index, profile in enumerate(_rows("profiles")):
        profile_id = _row_id("profiles", index, profile)
        profile_label = _row_label("profiles", index, profile)
        for feature_id in _string_list_field(profile_label, profile, "feature_ids"):
            edges.append({"type": "BUNDLES", "from": profile_id, "to": feature_id})
        for nested_profile_id in _string_list_field(profile_label, profile, "profile_ids"):
            edges.append({"type": "COMPOSES", "from": profile_id, "to": nested_profile_id})

    for index, release in enumerate(_rows("releases")):
        release_id = _row_id("releases", index, release)
        release_label = _row_label("releases", index, release)
        for boundary_id in _release_boundary_ids(release_label, release):
            edges.append({"type": "USES_BOUNDARY", "from": release_id, "to": boundary_id})
        for claim_id in _string_list_field(release_label, release, "claim_ids"):
            edges.append({"type": "PUBLISHES", "from": release_id, "to": claim_id})
        for evidence_id in _string_list_field(release_label, release, "evidence_ids"):
            edges.append({"type": "INCLUDES", "from": release_id, "to": evidence_id})

    for index, feature in enumerate(_rows("features")):
        feature_id = _row_id("features", index, feature)
        feature_label = _row_label("features", index, feature)
        for parent_feature_id in _string_list_field(feature_label, feature, "parent_feature_ids"):
            edges.append({"type": "CONTAINS", "from": parent_feature_id, "to": feature_id})
        for spec_id in _string_list_field(feature_label, feature, "spec_ids"):
            edges.append({"type": "SPECIFIED_BY", "from": feature_id, "to": spec_id})
        for required_feature_id in _string_list_field(feature_label, feature, "requires"):
            edges.append({"type": "REQUIRES", "from": feature_id, "to": required_feature_id})
        for test_id in _string_list_field(feature_label, feature, "test_ids"):
            edges.append({"type": "COVERED_BY", "from": feature_id, "to": test_id})

    spec_adr_ids: dict[str, list[str]] = {}
    for index, spec in enumerate(_rows("specs")):
        spec_id = _row_id("specs", index, spec)
        spec_label = _row_label("specs", index, spec)
        adr_ids = _string_list_field(spec_label, spec, "adr_ids")
        spec_adr_ids[spec_id] = adr_ids
        for adr_id in adr_ids:
            edges.append({"type": "DECIDED_BY", "from": spec_id, "to": adr_id})

    for index, feature in enumerate(_rows("features")):
        feature_id = _row_id("features", index, feature)
        feature_label = _row_label("features", index, feature)
        derived_adr_ids: set[str] = set()
        for spec_id in _string_list_field(feature_label, feature, "spec_ids"):
            derived_adr_ids.update(spec_adr_ids.get(spec_id, []))
        for adr_id in sorted(derived_adr_ids):
            edges.append({"type": "DECIDED_BY", "from": feature_id, "to": adr_id})

    for index, claim in enumerate(_rows("claims")):
        claim_id = _row_id("claims", index, claim)
        claim_label = _row_label("claims", index, claim)
        for feature_id in _string_list_field(claim_label, claim, "feature_ids"):
            edges.append({"type": "ASSERTS", "from": claim_id, "to": feature_id})

    for index, evidence in enumerate(_rows("evidence")):
        evidence_id = _row_id("evidence", index, evidence)
        evidence_label = _row_label("evidence", index, evidence)
        for test_id in _string_list_field(evidence_label, evidence, "test_ids"):
            edges.append({"type": "PRODUCES", "from": test_id, "to": evidence_id})
        for claim_id in _string_list_field(evidence_label, evidence, "claim_ids"):
            edges.append({"type": "SUPPORTS", "from": evidence_id, "to": claim_id})

    for index, issue in enumerate(_rows("issues")):
        issue_id = _row_id("issues", index, issue)
        issue_label = _row_label("issues", index, issue)
        for section_key in ("feature_ids", "claim_ids", "test_ids", "evidence_ids", "risk_ids"):
            for target_id in _string_list_field(issue_label, issue, section_key):
                edges.append({"type": "AFFECTS", "from": issue_id, "to": target_id})

    for index, risk in enumerate(_rows("risks")):
        risk_id = _row_id("risks", index, risk)
        risk_label = _row_label("risks", index, risk)
        for section_key in ("feature_ids", "claim_ids", "test_ids", "evidence_ids", "issue_ids"):
            for target_id in _string_list_field(risk_label, risk, section_key):
                edges.append({"type": "AFFECTS", "from": risk_id, "to": target_id})

    return {
        "nodes": nodes,
        "edges": edges,
    }
