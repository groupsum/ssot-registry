from __future__ import annotations

from ssot_views.reports import build_validation_report as _build_validation_report
from ssot_views.reports.validation_report import ValidationReport


def build_validation_report(
    registry: dict[str, object],
    registry_path: str,
    failures: list[str],
    warnings: list[str],
) -> ValidationReport:
    return _build_validation_report(registry, registry_path, failures, warnings)
