from __future__ import annotations


def _section_count(registry: dict[str, object], section: str) -> int:
    rows = registry.get(section)
    return len(rows) if isinstance(rows, list) else 0


def build_summary(registry: dict[str, object]) -> dict[str, object]:
    profile_status = {"passing": 0, "failing": 0, "draft": 0}
    profiles = registry.get("profiles", [])
    if not isinstance(profiles, list):
        profiles = []
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        if profile.get("status") == "draft":
            profile_status["draft"] += 1
        else:
            profile_status["passing"] += 1
    return {
        "counts": {
            "features": _section_count(registry, "features"),
            "profiles": _section_count(registry, "profiles"),
            "tests": _section_count(registry, "tests"),
            "claims": _section_count(registry, "claims"),
            "evidence": _section_count(registry, "evidence"),
            "issues": _section_count(registry, "issues"),
            "risks": _section_count(registry, "risks"),
            "boundaries": _section_count(registry, "boundaries"),
            "releases": _section_count(registry, "releases"),
            "adrs": _section_count(registry, "adrs"),
            "specs": _section_count(registry, "specs"),
        },
        "profile_status": profile_status,
    }
