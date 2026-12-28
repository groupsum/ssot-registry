from __future__ import annotations

from ssot_registry.model.enums import BIDIRECTIONAL_LINKS


def _link_ids(value: object) -> list[str] | None:
    # Structural and reference validators report malformed links. Preserve
    # valid IDs so an invalid entry cannot abort independent comparisons.
    if not isinstance(value, list):
        return None
    return [item for item in value if isinstance(item, str)]


def validate_bidirectional_links(
    index: dict[str, dict[str, dict[str, object]]],
    failures: list[str],
) -> None:
    for left_section, left_field, right_section, right_field in BIDIRECTIONAL_LINKS:
        for left_id, left_row in index[left_section].items():
            left_links = _link_ids(left_row.get(left_field, []))
            if left_links is None:
                continue
            for right_id in left_links:
                right_row = index[right_section].get(right_id)
                if right_row is None:
                    continue
                right_links = _link_ids(right_row.get(right_field, []))
                if right_links is not None and left_id not in right_links:
                    failures.append(
                        f"Bidirectional link drift: {left_section}.{left_id}.{left_field} contains {right_id} "
                        f"but {right_section}.{right_id}.{right_field} does not contain {left_id}"
                    )
