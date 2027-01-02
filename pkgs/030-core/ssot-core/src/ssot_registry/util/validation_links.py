from __future__ import annotations

from typing import TypeGuard


def valid_link_list(value: object) -> TypeGuard[list[str]]:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def diagnostic_link_ids(value: object) -> list[str]:
    """Retain usable IDs for diagnostics after separately reporting malformed links."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]
