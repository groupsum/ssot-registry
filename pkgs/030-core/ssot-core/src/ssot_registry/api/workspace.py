from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar

from ssot_contracts.workspace_formats import (
    WORKSPACE_SCHEMA_VERSION,
    workspace_artifact_formats,
)

from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jsonio import load_json
from ssot_registry.util.registry_lock import RegistryFileLock, write_json_atomic

_MANIFEST = Path(".ssot/workspace.json")
_REGISTRY = Path(".ssot/registry.json")
_ID = re.compile(r"repo:[a-z0-9][a-z0-9._-]*\Z")


T = TypeVar("T")


def serialized_workspace_write(operation: Callable[..., T]) -> Callable[..., T]:
    @wraps(operation)
    def wrapped(path: str | Path, *args: object, **kwargs: object) -> T:
        from ssot_registry.util.fs import resolve_registry_path

        root = find_workspace(resolve_registry_path(path).parent.parent)
        if root is None or kwargs.get("dry_run") or kwargs.get("no_sync") or kwargs.get("preflight_only"):
            return operation(path, *args, **kwargs)
        with RegistryFileLock(root / _MANIFEST, reason=f"workspace {wrapped.__name__}"):
            if (root / ".ssot/upgrade-pending.json").is_file():
                raise ValidationError("Resume the pending workspace upgrade before changing registry state")
            return operation(path, *args, **kwargs)

    return wrapped


def find_workspace(path: str | Path) -> Path | None:
    path = Path(path).expanduser().resolve()
    if path.is_file() or path.name == "registry.json":
        path = path.parent
    for directory in (path, *path.parents):
        if (directory / _MANIFEST).is_file():
            return directory
    return None


def workspace_root(path: str | Path | None = None, *, initializing: bool = False) -> Path:
    if path is None:
        root = find_workspace(Path.cwd())
        if root is None:
            raise ValidationError("No workspace found; supply --workspace PATH")
        return root
    root = Path(path).expanduser().resolve()
    if root.name == "workspace.json" and root.parent.name == ".ssot":
        root = root.parent.parent
    if not initializing and not (root / _MANIFEST).is_file():
        raise ValidationError(f"No workspace manifest at {root / _MANIFEST}")
    return root


def _directory(root: Path, relative: str) -> Path:
    if (
        not isinstance(relative, str)
        or not relative
        or "\\" in relative
        or ":" in relative
        or relative.startswith("/")
        or any(part in {"", ".", ".."} for part in relative.split("/") if relative != ".")
    ):
        raise ValidationError(f"Invalid workspace-relative directory: {relative!r}")
    directory = (root / relative).resolve()
    if not directory.is_relative_to(root):
        raise ValidationError(f"Workspace directory escapes the workspace: {relative}")
    return directory


def exact_registry(directory: Path) -> tuple[Path, dict[str, Any]]:
    path = directory / _REGISTRY
    if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()):
        raise ValidationError(f"Missing or external registry: {path}")
    registry = load_json(path)
    repo = registry.get("repo") if isinstance(registry, dict) else None
    if not isinstance(repo, dict) or not isinstance(repo.get("id"), str) or not _ID.fullmatch(repo["id"]):
        raise ValidationError(f"Invalid registry ID at {path}")
    return path, registry


@dataclass(frozen=True)
class Workspace:
    root: Path
    root_id: str
    members: dict[str, str]
    schema_version: str = WORKSPACE_SCHEMA_VERSION

    @property
    def manifest(self) -> Path:
        return self.root / _MANIFEST

    def directory(self, registry_id: str) -> Path:
        if registry_id not in self.members:
            raise ValidationError(f"Unknown workspace registry {registry_id}")
        directory = _directory(self.root, self.members[registry_id])
        if any((parent / _MANIFEST).is_file() for parent in (directory, *directory.parents) if parent != self.root and parent.is_relative_to(self.root)):
            raise ValidationError(f"Registry {registry_id} belongs to a nested workspace")
        return directory

    def registry(self, registry_id: str) -> tuple[Path, dict[str, Any]]:
        registry_id = self.root_id if registry_id == "root" else registry_id
        path, registry = exact_registry(self.directory(registry_id))
        if registry["repo"]["id"] != registry_id:
            raise ValidationError(f"Registry ID mismatch for {registry_id} at {path}")
        return path, registry

    def ordered_ids(self) -> list[str]:
        return [self.root_id, *sorted(set(self.members) - {self.root_id})]


def load_workspace(path: str | Path | None = None) -> Workspace:
    root = workspace_root(path)
    manifest = root / _MANIFEST
    if not manifest.resolve().is_relative_to(root):
        raise ValidationError(f"Workspace manifest escapes the workspace: {manifest}")
    data = load_json(manifest)
    if not isinstance(data, dict):
        raise ValidationError(f"Invalid workspace manifest: {manifest}")
    version = data.get("schema_version")
    fields = {"schema_version", "root_registry_id", "registries"}
    if version == WORKSPACE_SCHEMA_VERSION:
        fields.add("artifact_formats")
        if data.get("artifact_formats") != workspace_artifact_formats():
            raise ValidationError(f"Unsupported workspace artifact formats in {manifest}")
    elif version != "1":
        raise ValidationError(f"Unsupported workspace schema version {version!r} in {manifest}")
    if set(data) != fields:
        raise ValidationError(f"Invalid workspace manifest: {manifest}")
    members = data["registries"]
    root_id = data["root_registry_id"]
    if not isinstance(root_id, str) or not isinstance(members, dict) or members.get(root_id) != ".":
        raise ValidationError("Workspace root registry must map to '.'")
    directories = set()
    for registry_id, relative in members.items():
        if not _ID.fullmatch(registry_id):
            raise ValidationError(f"Invalid workspace registry ID: {registry_id}")
        directory = _directory(root, relative)
        if directory in directories or (directory == root and registry_id != root_id):
            raise ValidationError(f"Duplicate workspace directory: {relative}")
        directories.add(directory)
    return Workspace(root, root_id, members, version)


def workspace_payload(root_id: str, members: dict[str, str], version: str = WORKSPACE_SCHEMA_VERSION) -> dict[str, Any]:
    payload: dict[str, Any] = {"schema_version": version, "root_registry_id": root_id, "registries": members}
    if version == WORKSPACE_SCHEMA_VERSION:
        payload["artifact_formats"] = workspace_artifact_formats()
    return payload


def initialize_workspace(path: str | Path) -> dict[str, Any]:
    from . import document_catalog as catalog

    root = workspace_root(path, initializing=True)
    manifest = root / _MANIFEST
    with RegistryFileLock(manifest, reason="workspace initialization"):
        if manifest.exists():
            raise ValidationError(f"Workspace already exists at {manifest}")
        _, registry = exact_registry(root)
        root_id = registry["repo"]["id"]
        candidate, blobs = catalog.builtin_catalog(registry)
        desired = {row["id"]: row["content_sha256"] for rows in candidate["documents"].values() for row in rows}
        present = {
            row["id"]: row["content_sha256"]
            for section in catalog.SECTIONS for row in registry[section] if row.get("origin") == "ssot-origin"
        }
        ready = desired == present
        if ready:
            digest = catalog.save_catalog(root, candidate, blobs)
            catalog.publish_catalog(root, "builtin", digest)
        write_json_atomic(manifest, workspace_payload(root_id, {root_id: "."}))
    return {
        "passed": True, "root_registry_id": root_id, "workspace_path": manifest.as_posix(),
        "catalog_ready": ready, "schema_version": WORKSPACE_SCHEMA_VERSION,
    }


def workspace_entry(workspace: Workspace, registry_id: str) -> dict[str, Any]:
    directory = workspace.directory(registry_id)
    return {
        "registry_id": registry_id,
        "path": workspace.members[registry_id],
        "is_root": registry_id == workspace.root_id,
        "registry_path": (directory / _REGISTRY).as_posix(),
    }


def edit_workspace(path: str | Path | None, action: str, *, registry_id: str | None = None, relative: str | None = None) -> dict[str, Any]:
    from .validate import validate_registry

    root = workspace_root(path)
    manifest = root / _MANIFEST
    with RegistryFileLock(manifest, reason=f"workspace {action}"):
        workspace = load_workspace(root)
        if (root / ".ssot" / "catalog" / "sync-pending.json").is_file():
            raise ValidationError("Resume the pending document sync before changing workspace membership")
        if (root / ".ssot" / "upgrade-pending.json").is_file():
            raise ValidationError("Resume the pending workspace upgrade before changing membership")
        members = dict(workspace.members)
        if action == "add":
            if relative is None:
                raise ValidationError("Expected a workspace directory")
            directory = _directory(root, relative)
            path, registry = exact_registry(directory)
            registry_id = registry["repo"]["id"]
            if registry_id in members:
                raise ValidationError(f"Registry already enrolled: {registry_id}")
            report = validate_registry(path)
            if not report["passed"]:
                raise ValidationError(f"Cannot enroll {registry_id}: {report['failures']}")
        elif registry_id not in members or registry_id == workspace.root_id:
            raise ValidationError(f"Expected a child registry, got {registry_id}")
        if action == "remove":
            for other_id in workspace.ordered_ids():
                if other_id == registry_id:
                    continue
                _, registry = workspace.registry(other_id)
                for section in ("boundaries", "releases"):
                    for row in registry.get(section, []):
                        refs = row.get("workspace_members", []) + row.get("workspace_components", [])
                        if any(ref.get("registry_id") == registry_id for ref in refs):
                            raise ValidationError(f"{other_id}/{row['id']} references {registry_id}")
            old_path = members.pop(registry_id)
            result = {"registry_id": registry_id, "path": old_path}
        else:
            if relative is None:
                raise ValidationError("Expected a workspace directory")
            directory = _directory(root, relative)
            if directory == root or any(_directory(root, entry) == directory for key, entry in members.items() if key != registry_id):
                raise ValidationError(f"Duplicate workspace directory: {relative}")
            members[registry_id] = relative
            updated = Workspace(root, workspace.root_id, members)
            _, member_registry = updated.registry(registry_id)
            result = workspace_entry(updated, registry_id)
            state = member_registry["repo"].get("managed_docs") or {}
            result["docs_mode"] = state.get("mode", "local")
        write_json_atomic(manifest, workspace_payload(workspace.root_id, members, workspace.schema_version))
    return {"passed": True, **result}
