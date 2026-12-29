from __future__ import annotations


def boundary_member_ids(value: object) -> list[str]:
    """Keep usable boundary links after validation reports malformed members."""
    if not isinstance(value, list):
        return []
    return [member for member in value if isinstance(member, str)]
