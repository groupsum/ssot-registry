from __future__ import annotations

from typing import TypedDict

from .summary import build_summary


class ValidationReport(TypedDict):
    passed: bool
    registry_path: str
    failures: list[str]
    warnings: list[str]
    summary: dict[str, object]


def build_validation_report(
    registry: dict[str, object],
    registry_path: str,
    failures: list[str],
    warnings: list[str],
) -> ValidationReport:
    return {
        "passed": not failures,
        "registry_path": registry_path,
        "failures": failures,
        "warnings": warnings,
        "summary": build_summary(registry),
    }
