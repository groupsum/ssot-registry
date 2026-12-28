"""Validate pack-owned assurance declarations without running any test code."""

import re
from typing import Any

from .api import InvalidPackManifestError

# Links point upstream. Registry materialization derives reciprocal links.
SECTIONS = {
    "features": ("feat", "spec_ids", "spec"),
    "claims": ("clm", "feature_ids", "features"),
    "tests": ("tst", "claim_ids", "claims"),
    "evidence_requirements": ("evd", "test_ids", "tests"),
}


def validate_graph(graph: dict[str, Any], documents: dict[str, list[dict]]) -> None:
    if set(graph) != set(SECTIONS):
        raise InvalidPackManifestError(
            "Expected features, claims, tests and evidence_requirements"
        )
    known = {"spec": {row["id"] for row in documents.get("spec", [])}}
    for section, (prefix, field, parent) in SECTIONS.items():
        rows = graph[section]
        if not isinstance(rows, list) or not rows:
            raise InvalidPackManifestError(f"Expected nonempty {section}")
        ids: set[str] = set()
        used: set[str] = set()
        for row in rows:
            fields = {"id", "title", field}
            if section == "tests":
                fields.add("binding")
            if not isinstance(row, dict) or set(row) != fields:
                raise InvalidPackManifestError(f"Invalid {section} fields")
            key = row["id"]
            if (
                not isinstance(key, str)
                or not re.fullmatch(prefix + r":[a-z0-9][a-z0-9._-]*", key)
                or key in ids
            ):
                raise InvalidPackManifestError(
                    f"Invalid or duplicate {section} id: {key}"
                )
            if not isinstance(row["title"], str) or not row["title"].strip():
                raise InvalidPackManifestError(f"Missing title for {key}")
            if section == "tests" and row["binding"] != "package-module":
                raise InvalidPackManifestError(f"Unsupported test binding for {key}")
            links = row[field]
            if (
                not isinstance(links, list)
                or not links
                or not all(isinstance(v, str) for v in links)
                or len(set(links)) != len(links)
                or not set(links) <= known[parent]
            ):
                raise InvalidPackManifestError(f"Invalid {field} for {key}")
            ids.add(key)
            used.update(links)
        if parent != "spec" and used != known[parent]:
            raise InvalidPackManifestError(
                f"Unlinked {parent}: {sorted(known[parent] - used)}"
            )
        known[section] = ids
