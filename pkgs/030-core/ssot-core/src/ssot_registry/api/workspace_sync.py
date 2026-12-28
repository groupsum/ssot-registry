from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from typing import Any

from ssot_registry.util.errors import RegistryError, ValidationError
from ssot_registry.util.jsonio import load_json
from ssot_registry.util.registry_lock import RegistryFileLock, write_json_atomic

from . import document_catalog as catalog
from .document_proof import (
    HistoricalDocuments,
    retain_legacy_inputs,
    verify_frozen_documents,
)
from .validate import validate_registry_document
from .workspace import Workspace, load_workspace


def _validate(path: Path, registry: dict[str, Any], staged: tuple[dict[str, Any], dict[str, bytes]] | None = None) -> None:
    report = validate_registry_document(registry, path, path.parent.parent, staged_catalog=staged)
    if not report["passed"]:
        raise ValidationError(f"{path}: {'; '.join(report['failures'])}")


def _target_catalog(workspace: Workspace, source: str, digest: str | None, publish: bool) -> tuple[dict[str, Any], dict[str, bytes]]:
    if publish and source == "builtin" and digest is None:
        _, registry = workspace.registry("root")
        return catalog.builtin_catalog(registry)
    digest = digest or catalog.current_catalogs(workspace.root).get(source)
    if digest is None:
        raise ValidationError(f"No published root catalog for {source}; sync it at the root first")
    manifest = catalog.read_catalog(workspace.root, digest, source)
    return manifest, catalog.catalog_blobs(workspace.root, manifest)


def _planned_registry(
    workspace: Workspace, registry_id: str,
    staged: tuple[dict[str, Any], dict[str, bytes]],
) -> tuple[Path, dict[str, Any], dict[str, Any], list[HistoricalDocuments]]:
    path, current = workspace.registry(registry_id)
    root = path.parent.parent
    _validate(path, current)
    catalog.catalog_state(current)
    if registry_id == workspace.root_id and (staged[0]["source"] != "builtin" or current["repo"]["kind"] != "repo-local"):
        updated = current
    else:
        updated = catalog.registry_with_catalog(current, staged[0], workspace.root_id, mode="local")
    history: list[HistoricalDocuments] = []
    if updated != current:
        verify_frozen_documents(root, current, changing_catalog=True, history=history)
        _validate(path, updated, staged)
    else:
        verify_frozen_documents(root, current)
    return path, current, updated, history


def _commit_member(
    workspace: Workspace, registry_id: str, path: Path, current: dict[str, Any], updated: dict[str, Any],
    history: list[HistoricalDocuments],
    staged: tuple[dict[str, Any], dict[str, bytes]], digest: str,
) -> None:
    retain_legacy_inputs(path.parent.parent, history)
    if registry_id == workspace.root_id:
        catalog.publish_catalog(workspace.root, staged[0]["source"], digest)
    state = catalog.catalog_state(updated)
    if current != updated:
        if state is not None and state["mode"] == "local" and path.parent.parent != workspace.root:
            catalog.save_catalog(path.parent.parent, *staged)
        write_json_atomic(path, updated)


def sync_documents(
    workspace_path: str | Path, *, registry_id: str | None = None, all_registries: bool = False,
    source: str = "builtin", catalog_digest: str | None = None, dry_run: bool = False,
) -> dict[str, Any]:
    source = catalog.source_key(source)
    workspace = load_workspace(workspace_path)
    root_id = workspace.root_id
    registry_id = root_id if registry_id in {None, "root"} else registry_id
    ids = workspace.ordered_ids() if all_registries else [registry_id]
    publish = ids[0] == root_id
    if publish and catalog_digest is not None:
        raise ValidationError("An explicit catalog digest selects a child revision")
    journal_path = catalog.catalog_dir(workspace.root) / "sync-pending.json"
    with ExitStack() as locks:
        if not dry_run:
            locks.enter_context(RegistryFileLock(workspace.manifest, reason="workspace document sync"))
            if load_workspace(workspace.root) != workspace:
                raise ValidationError("Workspace membership changed while planning sync")
            for member in sorted(ids):
                try:
                    path, _ = workspace.registry(member)
                except (RegistryError, OSError, ValueError):
                    continue  # Report invalid members during the complete preflight.
                locks.enter_context(RegistryFileLock(path, reason="workspace document sync"))

        if (workspace.root / ".ssot/upgrade-pending.json").exists():
            raise ValidationError("Resume the pending workspace upgrade before syncing documents")
        journal = load_json(journal_path) if journal_path.is_file() else None
        if journal is not None:
            if not all_registries or journal["source"] != source or journal["members"] != workspace.members:
                raise ValidationError("An interrupted bulk document sync must be resumed with its original source and membership")
            digest = journal["digest"]
            current = catalog.current_catalogs(workspace.root).get(source)
            if current not in {journal["root_before_catalog"], digest}:
                raise ValidationError("Root catalog changed during the interrupted sync")
            staged = _target_catalog(workspace, source, digest, False)
        else:
            staged = _target_catalog(workspace, source, catalog_digest, publish)
            digest = catalog.json_digest(staged[0])
        if publish:
            catalog.verify_source_revision(workspace.root, staged[0])
        plans = {}
        results = {}
        for member in ids:
            try:
                path, current, updated, history = _planned_registry(workspace, member, staged)
                before, after = catalog.json_digest(current), catalog.json_digest(updated)
                if journal is not None:
                    recorded = journal["registries"][member]
                    if after != recorded["after"] or before not in {recorded["before"], recorded["after"]}:
                        raise ValidationError(f"Registry {member} changed during the interrupted sync")
                plans[member] = (path, current, updated, history)
                changed = before != after or (member == root_id and catalog.current_catalogs(workspace.root).get(source) != digest)
                before_catalog = (catalog.current_catalogs(workspace.root) if member == root_id else
                                  (catalog.catalog_state(current) or {}).get("source_locks", {})).get(source)
                results[member] = {
                    "status": "planned" if changed else "current", "before": before, "after": after,
                    "before_catalog": f"sha256:{before_catalog}" if before_catalog else None,
                    "target_catalog": f"sha256:{digest}",
                }
            except (RegistryError, OSError, ValueError) as exc:
                results[member] = {"status": "blocked", "error": str(exc)}

        response = {
            "passed": all(result["status"] != "blocked" for result in results.values()),
            "source": source,
            "catalog_digest": f"sha256:{digest}",
            "dry_run": dry_run,
            "resumed": journal is not None,
            "registries": results,
        }
        if dry_run or not response["passed"]:
            return response
        if journal is None and all(result["status"] == "current" for result in results.values()):
            return response
        if publish:
            catalog.save_catalog(workspace.root, *staged)
        if all_registries and journal is None:
            write_json_atomic(journal_path, {
                "source": source, "digest": digest, "members": workspace.members,
                "root_before_catalog": catalog.current_catalogs(workspace.root).get(source),
                "registries": {member: {key: result[key] for key in ("before", "after")} for member, result in results.items()},
            })
        for index, member in enumerate(ids):
            if results[member]["status"] == "current":
                continue
            try:
                _commit_member(workspace, member, *plans[member], staged, digest)
                results[member]["status"] = "committed"
            except (RegistryError, OSError, ValueError) as exc:
                results[member].update(status="failed", error=str(exc))
                for pending in ids[index + 1:]:
                    results[pending]["status"] = "pending"
                return {**response, "passed": False}
        if all_registries:
            journal_path.unlink()
        return response


def set_document_mode(
    workspace_path: str | Path, registry_id: str, mode: str, *, apply: bool = False,
) -> dict[str, Any]:
    workspace = load_workspace(workspace_path)
    if registry_id in {"root", workspace.root_id}:
        raise ValidationError("The workspace root is the catalog publisher")
    path, _ = workspace.registry(registry_id)
    root = path.parent.parent
    with ExitStack() as locks:
        if apply:
            locks.enter_context(RegistryFileLock(workspace.manifest, reason="document storage conversion"))
            locks.enter_context(RegistryFileLock(path, reason="document storage conversion"))
            if load_workspace(workspace.root) != workspace:
                raise ValidationError("Workspace membership changed during conversion")
        if (workspace.root / ".ssot/upgrade-pending.json").exists():
            raise ValidationError("Resume the pending workspace upgrade before changing document storage")
        _, current = workspace.registry(registry_id)
        _validate(path, current)
        state = catalog.catalog_state(current)
        history: list[HistoricalDocuments] = []
        if state is None:
            staged = _target_catalog(workspace, "builtin", None, False)
            expected = {row["id"]: row["content_sha256"] for rows in staged[0]["documents"].values() for row in rows}
            present = {
                row["id"]: row["content_sha256"]
                for section in catalog.SECTIONS for row in current[section] if row.get("origin") == "ssot-origin"
            }
            if present != expected:
                raise ValidationError("Legacy documents do not match the published root catalog; conversion preserves revisions")
            updated = catalog.registry_with_catalog(current, staged[0], workspace.root_id, mode=mode)
            pins = verify_frozen_documents(root, current, changing_catalog=True, history=history)
            catalogs = {("builtin", catalog.json_digest(staged[0])): staged}
        else:
            if state["mode"] == mode:
                return {"passed": True, "registry_id": registry_id, "mode": mode, "changed": False}
            updated = deepcopy(current)
            updated["repo"]["managed_docs"]["mode"] = mode
            pins = verify_frozen_documents(root, current)
            store = catalog.document_store(root, current)
            required = set(state["source_locks"].items())
            required.update((pin["source"], pin["catalog_digest"]) for pin in pins if "catalog_digest" in pin)
            catalogs = {}
            for source, digest in sorted(required):
                manifest = catalog.read_catalog(store, digest, source)
                catalogs[(source, digest)] = (manifest, catalog.catalog_blobs(store, manifest))
        if mode == "shared":
            for source, digest in catalogs:
                manifest = catalog.read_catalog(workspace.root, digest, source)
                catalog.catalog_blobs(workspace.root, manifest)
        if apply:
            retain_legacy_inputs(root, history)
            if mode == "local":
                for manifest, blobs in catalogs.values():
                    catalog.save_catalog(root, manifest, blobs)
            _validate(path, updated)
            verify_frozen_documents(root, updated)
            write_json_atomic(path, updated)
        return {
            "passed": True, "registry_id": registry_id, "mode": mode, "changed": apply,
            "dry_run": not apply, "catalog_digests": sorted({digest for _, digest in catalogs}),
            "retained_document_count": len(pins),
        }
