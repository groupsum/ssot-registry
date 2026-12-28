from __future__ import annotations

from pathlib import Path

from ssot_contracts.values import record

from ssot_registry.reports.validation_report import ValidationReport
from ssot_registry.util.errors import ValidationError
from ssot_registry.util.registry_lock import (
    RegistryFileLock,
    save_registry_json_locked,
    write_json_atomic,
)


def _repo_root_for_registry_path(registry_path: str | Path) -> Path:
    path = Path(registry_path)
    if path.name == "registry.json" and path.parent.name == ".ssot":
        return path.parent.parent
    if path.parent.name == ".ssot":
        return path.parent.parent
    return path.parent


def save_registry_unchecked(registry_path: str | Path, registry: dict[str, object]) -> None:
    save_registry_json_locked(registry_path, registry)


def save_registry(
    registry_path: str | Path,
    registry: dict[str, object],
    *,
    repo_root: str | Path | None = None,
    action: str = "saving registry",
    workspace_lifecycle: bool = False,
) -> ValidationReport:
    from ssot_registry.util.jsonio import load_json

    from .validate import validate_registry_document
    from .workspace_proof import protect_workspace_rows

    resolved_repo_root = Path(repo_root) if repo_root is not None else _repo_root_for_registry_path(registry_path)
    report = validate_registry_document(registry, registry_path, resolved_repo_root)
    if not report["passed"]:
        detail = "; ".join(report["failures"])
        raise ValidationError(f"Registry validation failed before {action}: {detail}")
    target = Path(registry_path)
    with RegistryFileLock(target, reason=action):
        if target.is_file():
            current = load_json(target)
            if record(current.get("repo", {})).get("managed_docs") != record(registry.get("repo", {})).get("managed_docs"):
                raise ValidationError("Managed document storage or locks changed; reload the registry before writing")
            protect_workspace_rows(resolved_repo_root, current, registry, lifecycle=workspace_lifecycle)
        write_json_atomic(target, registry)
    return report
