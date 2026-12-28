from __future__ import annotations

from pathlib import Path

from ssot_contracts.values import record, records, string

from ssot_registry.snapshots.boundary_snapshot import build_boundary_snapshot
from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jsonio import load_json, save_json
from ssot_registry.util.registry_lock import write_json_atomic

from .document_catalog import json_digest
from .document_proof import (
    boundary_snapshot_path,
    capture_documents,
    managed_proof_enabled,
    verify_document_pins,
)
from .load import load_registry
from .profile_resolution import resolve_boundary_feature_ids
from .save import save_registry
from .validate import validate_registry, validate_registry_document
from .workspace import serialized_workspace_write
from .workspace_proof import freeze_members


@serialized_workspace_write
def freeze_boundary(path: str | Path, boundary_id: str | None = None) -> dict[str, object]:
    registry_path, repo_root, registry = load_registry(path)

    preflight = validate_registry(registry_path)
    if not preflight["passed"]:
        raise ValidationError("Registry validation failed; boundary freeze refused")

    boundary_lookup = {row["id"]: row for row in records(registry["boundaries"])}
    selected_boundary_id = boundary_id or string(record(registry["program"])["active_boundary_id"])
    boundary = boundary_lookup.get(selected_boundary_id)
    if boundary is None:
        raise ValueError(f"Unknown boundary id: {selected_boundary_id}")

    pin_documents = managed_proof_enabled(repo_root, registry)
    previous = boundary_snapshot_path(repo_root, selected_boundary_id)
    if pin_documents and boundary.get("frozen") and previous.is_file():
        snapshot = load_json(previous)
        if "documents" not in snapshot:
            raise ValidationError(f"Cannot replace historical frozen boundary {selected_boundary_id}")
        verify_document_pins(repo_root, registry, snapshot["documents"])
        if snapshot.get("workspace_members", []) != freeze_members(repo_root, boundary):
            raise ValidationError(f"Child scope changed since {selected_boundary_id} was frozen")
        return {
            "passed": True, "registry_path": registry_path.as_posix(), "boundary_id": selected_boundary_id,
            "output_path": previous.as_posix(), "snapshot": snapshot["summary"], "documents": snapshot["documents"],
        }

    boundary["frozen"] = True
    boundary["status"] = "frozen"

    postflight = validate_registry_document(registry, registry_path, repo_root)
    if not postflight["passed"]:
        raise ValidationError("Registry validation failed after boundary freeze")

    features = {row["id"]: row for row in records(registry["features"])}
    from ssot_registry.validators.identity import build_index

    index = build_index(registry, [])
    resolved_feature_ids = resolve_boundary_feature_ids(boundary, index)
    selected_features = [features[feature_id] for feature_id in resolved_feature_ids if feature_id in features]
    members = freeze_members(repo_root, boundary)
    if not pin_documents:
        save_registry(registry_path, registry, workspace_lifecycle=True)
    snapshot, output_path = build_boundary_snapshot(
        repo_root,
        registry_path,
        boundary,
        selected_features,
    )
    if pin_documents:
        if previous.is_file():
            staged = load_json(previous)
            if (staged.get("boundary") != boundary or staged.get("features") != selected_features
                    or staged.get("workspace_members", []) != members or "documents" not in staged):
                raise ValidationError(f"Pending frozen snapshot for {selected_boundary_id} does not match current scope")
            verify_document_pins(repo_root, registry, staged["documents"])
            snapshot = staged
        else:
            snapshot["documents"] = capture_documents(repo_root, registry, selected_features)
            snapshot["registry_sha256"] = json_digest(registry)
            if members:
                snapshot["workspace_members"] = members
            write_json_atomic(output_path, snapshot)
        save_registry(registry_path, registry, workspace_lifecycle=True)
    else:
        save_json(output_path, snapshot)

    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "boundary_id": selected_boundary_id,
        "output_path": output_path.as_posix(),
        "snapshot": snapshot["summary"],
        **({"documents": snapshot["documents"], "workspace_members": members} if pin_documents else {}),
    }
