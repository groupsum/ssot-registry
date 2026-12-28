"""Check dynamic JSON values at the point where a specific shape is required."""

from typing import TypeGuard


def _is_record(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def record(value: object) -> dict[str, object]:
    if not _is_record(value):
        raise TypeError("Expected a JSON object with string keys")
    return value


def array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError("Expected a JSON array")
    return value


def records(value: object) -> list[dict[str, object]]:
    """Return the original list so that registry edits remain visible to callers."""
    if not isinstance(value, list) or not all(_is_record(item) for item in value):
        raise TypeError("Expected a list of JSON objects")
    return value


def strings(value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise TypeError("Expected a list of strings")
    return value


def string(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("Expected a string")
    return value
