from __future__ import annotations


def diagnostic_link_ids(value: object) -> list[str]:
    """Retain usable IDs for diagnostics after separately reporting malformed links."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]
