from __future__ import annotations

import base64
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ssot_contracts.workspace_formats import (
    WORKSPACE_SCHEMA_VERSION,
    workspace_artifact_formats,
)

from ssot_registry.model.enums import SCHEMA_VERSION
from ssot_registry.util.errors import RegistryError, ValidationError
from ssot_registry.util.fs import sha256_path
from ssot_registry.util.jsonio import load_json
from ssot_registry.util.registry_lock import (
    RegistryFileLock,
    write_bytes_atomic,
    write_json_atomic,
)
from ssot_registry.version import __version__

from .document_catalog import (
    catalog_blobs,
    current_catalogs,
    digest_bytes,
    projected_catalogs,
    read_catalog,
)
from .document_proof import verify_frozen_documents
from .upgrade import upgrade_registry
from .workspace import Workspace, load_workspace, workspace_payload
from .workspace_proof import verify_owned_certification
from .workspace_views import validate_workspace

_PENDING = ".ssot/upgrade-pending.json"
_INTERNAL = {"registry.json.lock", "workspace.json.lock", "upgrade-pending.json"}


def _member_path(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or path.anchor or ".." in path.parts or not path.parts or path.parts[0] != ".ssot":
        raise ValidationError(f"Upgrade cannot write outside the member's .ssot directory: {relative}")
    target = root / path
    if target.resolve() != target.absolute():
        raise ValidationError(f"Upgrade cannot follow a linked path: {target}")
    return target


def _digest(path: Path) -> str | None:
    return sha256_path(path) if path.is_file() else None


def _format_report(workspace: Workspace) -> dict[str, Any]:
    return {
        "from_schema_version": workspace.schema_version,
        "to_schema_version": WORKSPACE_SCHEMA_VERSION,
        "artifact_formats": workspace_artifact_formats(),
        "changed": workspace.schema_version != WORKSPACE_SCHEMA_VERSION,
    }


def _check_artifacts(workspace: Workspace) -> None:
    for source, digest in current_catalogs(workspace.root).items():
        catalog_blobs(workspace.root, read_catalog(workspace.root, digest, source))
    for member in workspace.ordered_ids():
        path, registry = workspace.registry(member)
        root = path.parent.parent
        projected_catalogs(root, registry)
        verify_frozen_documents(root, registry)
        for release in registry.get("releases", []):
            verify_owned_certification(root, registry, release)


def upgrade_workspace_format(path: str | Path | None = None, *, dry_run: bool = False) -> dict[str, Any]:
    workspace = load_workspace(path)
    with ExitStack() as locks:
        if not dry_run:
            locks.enter_context(RegistryFileLock(workspace.manifest, reason="workspace format upgrade"))
            workspace = load_workspace(workspace.root)
        if (workspace.root / _PENDING).exists() or (workspace.root / ".ssot/catalog/sync-pending.json").exists():
            raise ValidationError("Resume the pending workspace upgrade or document sync first")
        _check_artifacts(workspace)
        report = _format_report(workspace)
        if report["changed"] and not dry_run:
            write_json_atomic(workspace.manifest, workspace_payload(workspace.root_id, workspace.members))
        return {"passed": True, "dry_run": dry_run, "workspace_path": workspace.manifest.as_posix(), **report}


def _copy_member(workspace: Workspace, member: str, stage: Path) -> dict[str, str]:
    path, registry = workspace.registry(member)
    root = path.parent.parent
    staged_root = stage / workspace.members[member]
    for field in ("ssot_root", "adr_root", "spec_root", "schema_root"):
        relative = registry.get("paths", {}).get(field)
        if relative:
            _member_path(root, relative)
    for section in ("adrs", "specs"):
        for row in registry.get(section, []):
            if isinstance(row, dict) and isinstance(row.get("path"), str):
                _member_path(root, row["path"])

    hashes = {}
    for item in sorted(path.parent.rglob("*")):
        relative = item.relative_to(root)
        if len(relative.parts) == 2 and item.name in _INTERNAL:
            continue
        _member_path(root, relative.as_posix())
        target = staged_root / relative
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, target)
            hashes[relative.as_posix()] = sha256_path(target)

    # Registry validation only checks existence for test and evidence entry points.
    for section in ("tests", "evidence"):
        for row in registry.get(section, []):
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                continue
            relative = Path(row["path"])
            if relative.is_absolute() or (relative.parts and relative.parts[0] == ".ssot"):
                continue
            original = (root / relative).resolve()
            if not original.exists():
                continue
            if not original.is_relative_to(workspace.root):
                raise ValidationError(f"Relative {section} path escapes workspace staging: {relative}")
            target = stage / original.relative_to(workspace.root)
            if original.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
    return hashes


def _staged_changes(root: Path, before: dict[str, str]) -> dict[str, Any]:
    files = {
        path.relative_to(root).as_posix(): path
        for path in (root / ".ssot").rglob("*")
        if path.is_file() and path != root / ".ssot/workspace.json"
    }
    before = {name: digest for name, digest in before.items() if name != ".ssot/workspace.json"}
    changes = {}
    for name in sorted(files.keys() | before.keys()):
        path = files.get(name)
        old = before.get(name)
        new = _digest(path) if path is not None else None
        if old is not None and old != new and name.startswith((".ssot/releases/", ".ssot/catalog/")):
            raise ValidationError(f"Upgrade attempted to rewrite a retained proof or catalog: {name}")
        if old != new or name == ".ssot/registry.json":
            changes[name] = {
                "before": old, "after": new,
                "payload": base64.b64encode(path.read_bytes()).decode("ascii") if path is not None and old != new else None,
            }
    return changes


def _prepare(workspace: Workspace) -> tuple[dict[str, Any], dict[str, Any]]:
    reports, plans = {}, {}
    with TemporaryDirectory(prefix="ssot-upgrade-") as directory:
        stage = Path(directory).resolve()
        before = {}
        for member in workspace.ordered_ids():
            try:
                root = workspace.directory(member)
                if any(root.is_relative_to(workspace.directory(other) / ".ssot") for other in workspace.members if other != member):
                    raise ValidationError("A registry inside another member's .ssot directory cannot be batch-upgraded")
                before[member] = _copy_member(workspace, member, stage)
            except (RegistryError, OSError, ValueError) as exc:
                reports[member] = {"status": "blocked", "error": str(exc)}
        if reports:
            return {}, reports

        _check_artifacts(workspace)
        for member in workspace.ordered_ids():
            try:
                root = stage / workspace.members[member]
                path = root / ".ssot/registry.json"
                report = upgrade_registry(path)
                changes = _staged_changes(root, before[member])
                plans[member] = changes
                reports[member] = {
                    **report, "registry_path": workspace.registry(member)[0].as_posix(),
                    "status": "planned" if any(entry["before"] != entry["after"] for entry in changes.values()) else "current",
                }
            except (RegistryError, OSError, ValueError, KeyError, TypeError) as exc:
                reports[member] = {"status": "blocked", "error": str(exc)}
        if not any(report["status"] == "blocked" for report in reports.values()):
            validation = validate_workspace(stage)
            if not validation["passed"]:
                return {}, {**reports, "workspace_validation": {"status": "blocked", "validation": validation}}
    return plans, reports


def _check_plan(root: Path, plan: dict[str, Any]) -> bool:
    current = True
    for name, item in plan.items():
        path = _member_path(root, name)
        if path.exists() and not path.is_file():
            raise ValidationError(f"Upgrade file is no longer a regular file: {path}")
        if item["before"] != item["after"] and item["after"] is not None:
            payload = base64.b64decode(item["payload"] or "", validate=True)
            if digest_bytes(payload) != item["after"]:
                raise ValidationError(f"Upgrade journal payload is corrupt: {path}")
        observed = _digest(path)
        if observed not in {item["before"], item["after"]}:
            raise ValidationError(f"Upgrade file changed since preflight: {path}")
        current &= observed == item["after"]
    return current


def _commit_member(root: Path, plan: dict[str, Any]) -> None:
    # Stage replacement files first, then switch the registry and remove obsolete inputs.
    add = [name for name, item in plan.items() if item["payload"] is not None and name != ".ssot/registry.json"]
    remove = [name for name, item in plan.items() if item["after"] is None]
    for name in [*add, ".ssot/registry.json", *remove]:
        item = plan[name]
        path = _member_path(root, name)
        if _digest(path) == item["after"]:
            continue
        if item["after"] is None:
            path.unlink()
        else:
            write_bytes_atomic(path, base64.b64decode(item["payload"], validate=True))


def upgrade_all_registries(
    path: str | Path | None = None, *, target_version: str | None = None,
    dry_run: bool = False, write_report: bool = False,
) -> dict[str, Any]:
    if target_version is not None and target_version != __version__:
        raise ValidationError(f"Install target runtime {target_version} before upgrading")
    workspace = load_workspace(path)
    pending = workspace.root / _PENDING
    with ExitStack() as locks:
        if not dry_run:
            locks.enter_context(RegistryFileLock(workspace.manifest, reason="workspace registry upgrade"))
            workspace = load_workspace(workspace.root)
            for member in sorted(workspace.members):
                try:
                    member_path, _ = workspace.registry(member)
                except (RegistryError, OSError, ValueError):
                    continue  # Preflight reports the missing or invalid member.
                locks.enter_context(RegistryFileLock(member_path, reason="workspace registry upgrade"))
        if (workspace.root / ".ssot/catalog/sync-pending.json").exists():
            raise ValidationError("Resume the pending workspace document sync first")
        journal = load_json(pending) if pending.is_file() else None
        resumed = journal is not None
        if resumed:
            if (journal["members"] != workspace.members or journal["target"] != [__version__, SCHEMA_VERSION, WORKSPACE_SCHEMA_VERSION]
                    or workspace.schema_version not in {journal["format"]["from_schema_version"], WORKSPACE_SCHEMA_VERSION}):
                raise ValidationError("Workspace inventory or upgrade target changed since preflight")
            plans, reports, formats = journal["plans"], journal["reports"], journal["format"]
        else:
            plans, reports = _prepare(workspace)
            formats = _format_report(workspace)

        for member, plan in plans.items():
            try:
                reports[member]["status"] = "current" if _check_plan(workspace.directory(member), plan) else "planned"
            except (RegistryError, OSError, ValueError) as exc:
                reports[member].update(status="blocked", error=str(exc))
        response = {
            "passed": not any(report["status"] == "blocked" for report in reports.values()),
            "dry_run": dry_run, "resumed": resumed, "workspace": formats, "registries": reports,
        }
        if dry_run or not response["passed"]:
            return response
        if not resumed and (formats["changed"] or any(report["status"] == "planned" for report in reports.values())):
            write_json_atomic(pending, {
                "members": workspace.members, "target": [__version__, SCHEMA_VERSION, WORKSPACE_SCHEMA_VERSION],
                "format": formats, "plans": plans, "reports": reports,
            })
        ids = workspace.ordered_ids()
        for idx, member in enumerate(ids):
            if reports[member]["status"] == "current":
                continue
            try:
                _commit_member(workspace.directory(member), plans[member])
                reports[member]["status"] = "committed"
            except (RegistryError, OSError, ValueError) as exc:
                reports[member].update(status="failed", error=str(exc))
                for remaining in ids[idx + 1:]:
                    if reports[remaining]["status"] == "planned":
                        reports[remaining]["status"] = "pending"
                return {**response, "passed": False}
        validation = validate_workspace(workspace.root)
        if not validation["passed"]:
            return {**response, "passed": False, "validation": validation}
        if workspace.schema_version != WORKSPACE_SCHEMA_VERSION:
            write_json_atomic(workspace.manifest, workspace_payload(workspace.root_id, workspace.members))
        if write_report:
            output = workspace.root / ".ssot/reports/workspace/upgrade.report.json"
            response["report_path"] = output.as_posix()
            write_json_atomic(output, response)
        pending.unlink(missing_ok=True)
        return response
