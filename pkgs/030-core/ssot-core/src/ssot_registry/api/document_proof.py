from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ssot_registry.model.ids import filesystem_safe_id
from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jcs import load_jcs_json
from ssot_registry.util.jsonio import load_json
from ssot_registry.util.registry_lock import write_bytes_atomic

from .document_catalog import (
    _store_path,
    catalog_state,
    digest_bytes,
    digest_key,
    document_store,
    put_blob,
    read_blob,
    read_catalog,
)
from .workspace import find_workspace


def boundary_snapshot_path(root: Path, boundary_id: str) -> Path:
    return root / ".ssot" / "releases" / "boundaries" / f"{filesystem_safe_id(boundary_id)}.snapshot.json"


def managed_proof_enabled(root: Path, registry: dict[str, Any]) -> bool:
    return catalog_state(registry) is not None or find_workspace(root) is not None


def capture_documents(
    root: Path, registry: dict[str, Any], features: Iterable[dict[str, Any]],
) -> list[dict[str, str]]:
    state = catalog_state(registry)
    captured = []
    for row in _governing_rows(registry, features):
        document_id = row["id"]
        key = row["content_sha256"]
        pin = {"document_id": document_id, "digest": key}
        if "catalog_source" in row:
            if state is None:
                raise ValidationError("Missing catalog state for managed document")
            pin["source"] = row["catalog_source"]
            pin["catalog_digest"] = state["source_locks"][pin["source"]]
            read_blob(document_store(root, registry), key)
        else:
            data = _verified_legacy_document(root, row)
            put_blob(root, data)
        captured.append(pin)
    return captured


def _governing_rows(registry: dict[str, Any], features: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = {row["id"]: row for section in ("adrs", "specs") for row in registry[section]}
    pending = {spec_id for feature in features for spec_id in feature.get("spec_ids", [])}
    captured = {}
    while pending:
        document_id = pending.pop()
        if document_id in captured:
            continue
        if document_id not in rows:
            raise ValidationError(f"Historical governing document is missing: {document_id}")
        row = rows[document_id]
        captured[document_id] = row
        pending.update(row.get("adr_ids", []))
        pending.update(row.get("supersedes", []))
        pending.update(row.get("superseded_by", []))
    return [captured[key] for key in sorted(captured)]


def _verified_legacy_document(root: Path, row: dict[str, Any]) -> bytes:
    original = (root / row["path"]).resolve()
    key = digest_key(row["content_sha256"])
    if original.is_relative_to(root.resolve()) and original.is_file():
        data = original.read_bytes().replace(b"\r\n", b"\n")
        if digest_bytes(data) == key:
            return data
    return read_blob(root, key)


@dataclass(frozen=True)
class HistoricalDocuments:
    registry_digest: str
    registry_bytes: bytes
    objects: dict[str, bytes]
    pins: list[dict[str, str]]


def _legacy_inputs(root: Path, snapshot: dict[str, Any]) -> HistoricalDocuments:
    key = digest_key(snapshot.get("registry_sha256", ""))
    archived = _store_path(root, "history", f"{key}.json")
    live = root / ".ssot" / "registry.json"
    for path in (archived, live):
        if path.is_file():
            source = path.read_bytes()
            if digest_bytes(source) == key:
                break
    else:
        raise ValidationError(f"Frozen boundary {snapshot['boundary']['id']} has no verifiable historical registry sha256:{key}")
    original = load_jcs_json(source.decode("utf-8"), source=key)
    original_boundary = next((row for row in original["boundaries"] if row["id"] == snapshot["boundary"]["id"]), None)
    if original_boundary != snapshot["boundary"]:
        raise ValidationError("Historical boundary does not match the original registry")
    features = {row["id"]: row for row in original["features"]}
    scoped = snapshot.get("features", [])
    if any(features.get(row["id"]) != row for row in scoped):
        raise ValidationError("Historical feature scope does not match the original registry")
    objects = {}
    pins = []
    for row in _governing_rows(original, scoped):
        digest = digest_key(row["content_sha256"])
        objects[digest] = _verified_legacy_document(root, row)
        pins.append({"document_id": row["id"], "digest": digest})
    return HistoricalDocuments(key, source, objects, pins)


def retain_legacy_inputs(root: Path, inputs: Iterable[HistoricalDocuments]) -> None:
    for item in inputs:
        for data in item.objects.values():
            put_blob(root, data)
        path = _store_path(root, "history", f"{item.registry_digest}.json")
        if not path.exists():
            write_bytes_atomic(path, item.registry_bytes)


def verify_document_pins(root: Path, registry: dict[str, Any], pins: Iterable[dict[str, str]]) -> None:
    for pin in pins:
        document_id = pin["document_id"]
        if "catalog_digest" in pin:
            store = document_store(root, registry)
            manifest = read_catalog(store, pin["catalog_digest"], pin["source"])
            if not any(
                row["id"] == document_id and row["content_sha256"] == pin["digest"]
                for rows in manifest["documents"].values()
                for row in rows
            ):
                raise ValidationError(f"Frozen document {document_id} does not match its catalog pin")
        else:
            store = root
        try:
            read_blob(store, pin["digest"])
        except ValidationError as exc:
            raise ValidationError(f"Frozen document {document_id}: {exc}") from exc


def verify_frozen_documents(
    root: Path, registry: dict[str, Any], *, changing_catalog: bool = False,
    history: list[HistoricalDocuments] | None = None,
) -> list[dict[str, str]]:
    directory = root / ".ssot" / "releases" / "boundaries"
    pins = []
    snapshots = {path.name: load_json(path) for path in sorted(directory.glob("*.snapshot.json"))}
    for boundary in registry.get("boundaries", []):
        if not boundary.get("frozen"):
            continue
        path = boundary_snapshot_path(root, boundary["id"])
        if (path.name not in snapshots and changing_catalog) and (boundary.get("feature_ids") or boundary.get("profile_ids")):
            raise ValidationError(f"Frozen boundary {boundary['id']} has no historical snapshot")
    for snapshot in snapshots.values():
        if "documents" in snapshot:
            verify_document_pins(root, registry, snapshot["documents"])
            pins.extend(snapshot["documents"])
        elif changing_catalog and any(feature.get("spec_ids") for feature in snapshot.get("features", [])):
            recovered = _legacy_inputs(root, snapshot)
            pins.extend(recovered.pins)
            if history is not None:
                history.append(recovered)
    return pins


def verify_release_documents(root: Path, registry: dict[str, Any], boundary_ids: Iterable[str]) -> dict[str, list[dict[str, str]]]:
    reports = {}
    boundaries = {row["id"]: row for row in registry.get("boundaries", [])}
    for boundary_id in boundary_ids:
        path = boundary_snapshot_path(root, boundary_id)
        if path.is_file():
            snapshot = load_json(path)
            if "documents" in snapshot:
                if snapshot["boundary"] != boundaries.get(boundary_id):
                    raise ValidationError(f"Frozen boundary snapshot no longer matches {boundary_id}")
                verify_document_pins(root, registry, snapshot["documents"])
                reports[boundary_id] = snapshot["documents"]
                continue
            if managed_proof_enabled(root, registry) and boundaries.get(boundary_id, {}).get("frozen"):
                if snapshot.get("boundary") != boundaries[boundary_id]:
                    raise ValidationError(f"Historical boundary snapshot no longer matches {boundary_id}")
                reports[boundary_id] = (
                    _legacy_inputs(root, snapshot).pins
                    if any(feature.get("spec_ids") for feature in snapshot.get("features", []))
                    else []
                )
                continue
        if managed_proof_enabled(root, registry) and boundaries.get(boundary_id, {}).get("frozen"):
            raise ValidationError(f"Frozen boundary {boundary_id} has no pinned document proof; use boundary freeze")
    return reports
