from __future__ import annotations

import re
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from typing import Any

from ssot_contracts.workspace_formats import CATALOG_SCHEMA_VERSION

from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jsonio import load_json, stable_json_dumps
from ssot_registry.util.registry_lock import write_bytes_atomic, write_json_atomic

from .workspace import find_workspace, load_workspace

_DIGEST = re.compile(r"(?:sha256:)?([a-f0-9]{64})\Z")
_SOURCE = re.compile(r"(?:builtin|pack:[a-z0-9][a-z0-9._-]*)\Z")
SECTIONS = {"adrs": "adr", "specs": "spec"}


def digest_bytes(data: bytes) -> str:
    return sha256(data).hexdigest()


def json_digest(data: object) -> str:
    return digest_bytes(stable_json_dumps(data).encode("utf-8"))


def digest_key(digest: str) -> str:
    match = _DIGEST.fullmatch(digest) if isinstance(digest, str) else None
    if match is None:
        raise ValidationError(f"Invalid SHA-256 digest: {digest!r}")
    return match[1]


def source_key(source: str) -> str:
    if not isinstance(source, str) or not _SOURCE.fullmatch(source):
        raise ValidationError(f"Invalid catalog source: {source!r}")
    return source


def catalog_dir(root: Path) -> Path:
    directory = root / ".ssot" / "catalog"
    if not directory.resolve().is_relative_to(root.resolve()):
        raise ValidationError(f"Catalog escapes registry: {directory}")
    return directory


def _store_path(root: Path, folder: str, filename: str) -> Path:
    directory = catalog_dir(root)
    path = directory / folder / filename
    if not path.resolve().is_relative_to(directory.resolve()):
        raise ValidationError(f"Catalog object escapes its store: {path}")
    return path


def read_blob(root: Path, digest: str) -> bytes:
    key = digest_key(digest)
    path = _store_path(root, "objects", f"{key}.blob")
    if not path.is_file():
        raise ValidationError(f"Missing document object sha256:{key} in {root}")
    data = path.read_bytes()
    if digest_bytes(data) != key:
        raise ValidationError(f"Document object digest mismatch: {path}")
    return data


def put_blob(root: Path, data: bytes) -> str:
    digest = digest_bytes(data)
    path = _store_path(root, "objects", f"{digest}.blob")
    if path.exists():
        read_blob(root, digest)
    else:
        write_bytes_atomic(path, data)
    return digest


def catalog_state(registry: dict[str, Any]) -> dict[str, Any] | None:
    repo = registry.get("repo")
    state = repo.get("managed_docs") if isinstance(repo, dict) else None
    if state is None:
        return None
    if (
        not isinstance(state, dict)
        or state.get("mode") not in {"shared", "local"}
        or not isinstance(state.get("source_locks"), dict)
        or not isinstance(state.get("catalog_registry_id"), str)
    ):
        raise ValidationError("Invalid managed document storage state")
    for source, digest in state["source_locks"].items():
        source_key(source)
        digest_key(digest)
    return state


def document_store(root: Path, registry: dict[str, Any]) -> Path:
    state = catalog_state(registry)
    if state is None or state["mode"] == "local":
        return root
    workspace = find_workspace(root)
    if workspace is None:
        raise ValidationError(f"Shared documents for {root} require the workspace root")
    inventory = load_workspace(workspace)
    if inventory.root_id != state["catalog_registry_id"]:
        raise ValidationError("Managed document catalog workspace ID mismatch")
    return inventory.root


def read_catalog(root: Path, digest: str, source: str) -> dict[str, Any]:
    key = digest_key(digest)
    path = _store_path(root, "manifests", f"{key}.json")
    if not path.is_file():
        raise ValidationError(f"Missing catalog sha256:{key} in {root}")
    manifest = load_json(path)
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != CATALOG_SCHEMA_VERSION
        or manifest.get("source") != source
        or not isinstance(manifest.get("source_revision"), str)
        or not isinstance(manifest.get("documents"), dict)
        or set(manifest["documents"]) != set(SECTIONS)
        or any(
            not isinstance(rows, list) or any(
                not isinstance(row, dict) or not all(key in row for key in ("id", "number", "path", "content_sha256"))
                for row in rows
            )
            for rows in manifest["documents"].values()
        )
        or json_digest(manifest) != key
    ):
        raise ValidationError(f"Catalog identity or digest mismatch: {path}")
    return manifest


def save_catalog(root: Path, manifest: dict[str, Any], blobs: dict[str, bytes]) -> str:
    for rows in manifest["documents"].values():
        for row in rows:
            key = digest_key(row["content_sha256"])
            if put_blob(root, blobs[key]) != key:
                raise ValidationError(f"Catalog contains incorrect document bytes: {row['id']}")
    key = json_digest(manifest)
    path = _store_path(root, "manifests", f"{key}.json")
    if path.exists():
        read_catalog(root, key, manifest["source"])
    else:
        write_json_atomic(path, manifest)
    return key


def catalog_blobs(root: Path, manifest: dict[str, Any]) -> dict[str, bytes]:
    return {
        key: read_blob(root, key)
        for key in {row["content_sha256"] for rows in manifest["documents"].values() for row in rows}
    }


def current_catalogs(root: Path) -> dict[str, str]:
    path = _store_path(root, ".", "current.json")
    catalogs = load_json(path) if path.is_file() else {}
    if not isinstance(catalogs, dict):
        raise ValidationError(f"Invalid catalog pointers: {path}")
    return {source_key(source): digest_key(digest) for source, digest in catalogs.items()}


def verify_source_revision(root: Path, manifest: dict[str, Any]) -> None:
    directory = catalog_dir(root) / "manifests"
    candidate = json_digest(manifest)
    for path in sorted(directory.glob("*.json")):
        if path.stem == candidate:
            continue
        existing = load_json(path)
        if existing.get("source") == manifest["source"] and existing.get("source_revision") == manifest["source_revision"]:
            raise ValidationError(f"Catalog {manifest['source']} revision {manifest['source_revision']} already has a different digest")


def publish_catalog(root: Path, source: str, digest: str) -> None:
    catalogs = current_catalogs(root)
    if catalogs.get(source) != digest:
        catalogs[source] = digest
        write_json_atomic(_store_path(root, ".", "current.json"), catalogs)


def builtin_catalog(registry: dict[str, Any]) -> tuple[dict[str, Any], dict[str, bytes]]:
    from ssot_registry.model.document import read_manifest_document_bytes
    from ssot_registry.model.schema_version import schema_version_meets_minimum
    from ssot_registry.util.document_io import (
        build_document_payload,
        document_body_from_payload,
        dump_document_text,
        load_document_text,
        normalize_document_payload,
    )
    from ssot_registry.version import __version__

    from .documents import _manifest_row_to_registry_row, load_document_manifest

    documents = {section: [] for section in SECTIONS}
    blobs = {}
    for section, kind in SECTIONS.items():
        for entry in load_document_manifest(kind):
            if entry.get("origin") != "ssot-origin" or not schema_version_meets_minimum(registry["schema_version"], entry.get("minimum_schema_version", 0)):
                continue
            row = _manifest_row_to_registry_row(registry, kind, entry)
            raw = read_manifest_document_bytes(kind, entry).decode("utf-8-sig")
            body = document_body_from_payload(kind, normalize_document_payload(kind, load_document_text(raw, source=entry["filename"])))
            payload = dump_document_text(build_document_payload(kind, row, body), Path(row["path"])).encode("utf-8")
            key = digest_bytes(payload)
            row["content_sha256"] = key
            documents[section].append(row)
            blobs[key] = payload
        documents[section].sort(key=lambda row: row["id"])
    return {"schema_version": CATALOG_SCHEMA_VERSION, "source": "builtin", "source_revision": __version__, "documents": documents}, blobs


def registry_with_catalog(registry: dict[str, Any], manifest: dict[str, Any], root_id: str, *, mode: str) -> dict[str, Any]:
    result = deepcopy(registry)
    state = catalog_state(result) or {"mode": mode, "catalog_registry_id": root_id, "source_locks": {}}
    if state["catalog_registry_id"] != root_id:
        raise ValidationError("Registry is bound to another document catalog")
    source = manifest["source"]
    state["source_locks"][source] = json_digest(manifest)
    result["repo"]["managed_docs"] = state
    for kind, reservations in manifest.get("reservations", {}).items():
        target = result["document_id_reservations"][kind]
        for reservation in reservations:
            if reservation not in target:
                if any(item["start"] <= reservation["end"] and reservation["start"] <= item["end"] for item in target):
                    raise ValidationError(f"Catalog {source} conflicts with an existing {kind} reservation")
                target.append(deepcopy(reservation))
        target.sort(key=lambda item: (item["start"], item["end"]))
    for section in SECTIONS:
        retained = [
            row for row in result[section]
            if row.get("catalog_source") != source
            and not (source == "builtin" and row.get("origin") == "ssot-origin" and row.get("managed") is True)
            and not (source == row.get("source_pack_id") and row.get("managed") is True)
        ]
        rows = [dict(row, catalog_source=source) for row in manifest["documents"][section]]
        if {row["id"] for row in rows}.intersection(row["id"] for row in retained):
            raise ValidationError(f"Managed catalog {source} conflicts with an existing {section} ID")
        result[section] = sorted(retained + rows, key=lambda row: (row["number"], row["id"]))
    return result


def projected_catalogs(
    root: Path,
    registry: dict[str, Any],
    staged: tuple[dict[str, Any], dict[str, bytes]] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, bytes]]:
    state = catalog_state(registry)
    if state is None:
        return {}, {}
    store = document_store(root, registry) if state["source_locks"] else root
    rows = {}
    blobs = {}
    for source, digest in state["source_locks"].items():
        if staged is not None and staged[0]["source"] == source and json_digest(staged[0]) == digest_key(digest):
            manifest, payloads = staged
        else:
            manifest = read_catalog(store, digest, source)
            payloads = catalog_blobs(store, manifest)
        for section in SECTIONS:
            for row in manifest["documents"][section]:
                if row["id"] in rows:
                    raise ValidationError(f"Conflicting managed document ID {row['id']}")
                rows[row["id"]] = dict(row, catalog_source=source)
        blobs.update(payloads)
    return rows, blobs


def managed_document_path(root: Path, row: dict[str, Any]) -> Path:
    if "catalog_source" not in row:
        return root / row["path"]
    registry = load_json(root / ".ssot" / "registry.json")
    store = document_store(root, registry)
    key = digest_key(row["content_sha256"])
    read_blob(store, key)
    return _store_path(store, "objects", f"{key}.blob")


def materialized_pack_catalog(
    root: Path, registry: dict[str, Any], source: str, revision: str, document_ids: set[str],
) -> tuple[dict[str, Any], dict[str, bytes]]:
    from ssot_registry.model.document import reservation_kind_key

    documents = {section: [] for section in SECTIONS}
    reservations = {}
    blobs = {}
    for section, kind in SECTIONS.items():
        for row in registry[section]:
            if row["id"] not in document_ids or row.get("source_pack_id") != source:
                continue
            content = (root / row["path"]).read_bytes().replace(b"\r\n", b"\n")
            key = digest_bytes(content)
            if key != row["content_sha256"]:
                raise ValidationError(f"Cannot publish an altered pack document {row['id']}")
            documents[section].append(row)
            reservation_key = reservation_kind_key(kind)
            ranges = reservations.setdefault(reservation_key, [])
            for reservation in registry["document_id_reservations"][reservation_key]:
                if reservation["start"] <= row["number"] <= reservation["end"] and reservation not in ranges:
                    ranges.append(reservation)
            blobs[key] = content
    if not blobs:
        raise ValidationError(f"Pack has no materialized extension documents: {source}")
    return {
        "schema_version": CATALOG_SCHEMA_VERSION, "source": source_key(source), "source_revision": revision,
        "documents": documents, "reservations": reservations,
    }, blobs
