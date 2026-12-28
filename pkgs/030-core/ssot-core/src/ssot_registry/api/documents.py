from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ssot_contracts.values import record, records

from ssot_registry.guards.document_lifecycle import (
    append_status_note,
    apply_status_transition,
    assert_mutable_document,
    validate_create_status,
)
from ssot_registry.guards.document_supersession import apply_supersession
from ssot_registry.model.document import (
    DOCUMENT_ORIGINS,
    DOCUMENT_SLUG_PATTERN,
    DOCUMENT_STATUSES,
    EXTENSION_PACK_RESERVATION_PREFIX,
    SPEC_KINDS,
    build_document_path,
    canonical_manifest_document_sha256,
    default_document_id_reservations,
    is_extension_pack_reservation_owner,
    normalize_document_id,
    read_manifest_document_bytes,
    reservation_kind_key,
    section_for_document_kind,
)
from ssot_registry.model.document import (
    load_document_manifest as load_packaged_document_manifest,
)
from ssot_registry.model.registry import normalize_repo_kind
from ssot_registry.model.schema_version import schema_version_meets_minimum
from ssot_registry.util.document_io import (
    build_document_payload,
    document_body_from_payload,
    dump_document_text,
    load_document_text,
    load_document_yaml,
    normalize_document_payload,
    validate_document_payload,
)
from ssot_registry.util.errors import ValidationError
from ssot_registry.util.fs import sha256_normalized_text_path
from ssot_registry.version import __version__

from .load import load_registry
from .save import save_registry
from .validate import validate_registry_document


def load_document_manifest(kind: str) -> list[dict[str, Any]]:
    return deepcopy(load_packaged_document_manifest(kind))


def _document_label(kind: str) -> str:
    return "ADR" if kind == "adr" else "spec"


def _row_lookup(registry: dict[str, Any], kind: str) -> dict[str, dict[str, Any]]:
    section = section_for_document_kind(kind)
    rows = registry.get(section, [])
    if not isinstance(rows, list):
        return {}
    return {row["id"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)}


def _sort_document_rows(registry: dict[str, Any], kind: str) -> None:
    section = section_for_document_kind(kind)
    registry[section] = sorted(
        registry.get(section, []),
        key=lambda row: (row.get("number", 0), row.get("id", "")),
    )


def _load_authored_payload(kind: str, body_file: str | Path) -> dict[str, Any]:
    path = Path(body_file)
    suffix = path.suffix.lower()
    if suffix not in {".yaml", ".json"}:
        raise ValidationError(f"{_document_label(kind)} body-file must be .json or .yaml, got {path.name}")
    payload = normalize_document_payload(kind, load_document_yaml(path))
    payload_kind = payload.get("kind")
    if payload_kind is not None and payload_kind != kind:
        raise ValidationError(f"{_document_label(kind)} body-file kind must be {kind}, got {payload_kind}")
    return payload


def _inline_body_payload(kind: str, *, title: str, body: str) -> dict[str, Any]:
    if not isinstance(body, str) or not body.strip():
        raise ValidationError(f"{_document_label(kind)} body must be a non-empty string")
    payload: dict[str, Any] = {"kind": kind, "title": title, "body": body}
    if kind == "spec":
        payload["spec_kind"] = "local-policy"
    return normalize_document_payload(kind, payload)


def _apply_spec_adr_ids(payload: dict[str, Any], adr_ids: list[str] | None) -> dict[str, Any]:
    if adr_ids is None:
        return payload
    payload["adr_ids"] = list(adr_ids)
    return payload


def _resolve_authored_payload(
    kind: str,
    *,
    title: str,
    body: str | None = None,
    body_file: str | Path | None = None,
    require_one: bool,
) -> dict[str, Any]:
    if body is not None and body_file is not None:
        raise ValidationError(f"{_document_label(kind)} accepts only one of body or body_file")
    if body is not None:
        return _inline_body_payload(kind, title=title, body=body)
    if body_file is not None:
        return _load_authored_payload(kind, body_file)
    if require_one:
        raise ValidationError(f"{_document_label(kind)} requires exactly one of body or body_file")
    raise ValidationError(f"{_document_label(kind)} expected body content")


def _write_document(repo_root: Path, row: dict[str, Any], payload: dict[str, Any], kind: str) -> str:
    document_payload = build_document_payload(kind, row, document_body_from_payload(kind, payload))
    validate_document_payload(kind, document_payload, expected_row=row)
    target = repo_root / row["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(dump_document_text(document_payload, target))
    return sha256_normalized_text_path(target)


def _rewrite_document_from_existing_payload(repo_root: Path, row: dict[str, Any], kind: str) -> str:
    payload = normalize_document_payload(kind, load_document_yaml(repo_root / row["path"]))
    validate_document_payload(kind, payload)
    return _write_document(repo_root, row, payload, kind)


def _build_authored_row(
    registry: dict[str, Any],
    kind: str,
    *,
    number: int,
    slug: str,
    title: str,
    content_sha256: str,
    origin: str,
    status: str | None = None,
    note: str | None = None,
    spec_kind: str | None = None,
    adr_ids: list[str] | None = None,
) -> dict[str, Any]:
    row = {
        "id": normalize_document_id(kind, number),
        "number": number,
        "slug": slug,
        "title": title,
        "path": build_document_path(registry["paths"], kind, number, slug),
        "origin": origin,
        "managed": False,
        "immutable": False,
        "package_version": registry.get("tooling", {}).get("ssot_registry_version", __version__),
        "content_sha256": content_sha256,
    }
    row["status"] = status or "draft"
    row["supersedes"] = []
    row["superseded_by"] = []
    row["status_notes"] = []
    if note is not None:
        append_status_note(row, status=row["status"], note=note)
    if kind == "spec":
        default_kind = "local-policy" if origin == "repo-local" else "governance"
        row["kind"] = spec_kind or default_kind
        row["adr_ids"] = list(adr_ids or [])
    return row


def _repo_kind(registry: dict[str, Any]) -> str:
    repo = registry.get("repo")
    if isinstance(repo, dict):
        return normalize_repo_kind(repo.get("kind"))
    return "repo-local"


def _manifest_row_to_registry_row(registry: dict[str, Any], kind: str, manifest_entry: dict[str, Any]) -> dict[str, Any]:
    row = {
        "id": manifest_entry["id"],
        "number": manifest_entry["number"],
        "slug": manifest_entry["slug"],
        "title": manifest_entry["title"],
        "path": manifest_entry["target_path"],
        "origin": manifest_entry["origin"],
        "managed": True,
        "immutable": bool(manifest_entry["immutable"]),
        "package_version": __version__,
        "content_sha256": canonical_manifest_document_sha256(kind, manifest_entry),
    }
    row["status"] = manifest_entry.get("status", "draft")
    row["supersedes"] = manifest_entry.get("supersedes", [])
    row["superseded_by"] = manifest_entry.get("superseded_by", [])
    row["status_notes"] = manifest_entry.get("status_notes", [])
    if kind == "spec":
        row["kind"] = manifest_entry.get("kind", "normative")
        row["adr_ids"] = manifest_entry.get("adr_ids", [])
    return row


def _packaged_manifest_entries(kind: str) -> list[dict[str, Any]]:
    manifest_entries = load_packaged_document_manifest(kind, include_untrusted=True)
    untrusted_extension_catalogs = sorted(
        {
            str(entry.get("catalog_id", ""))
            for entry in manifest_entries
            if entry.get("origin") == "extension-pack" and not bool(entry.get("trusted", False))
        }
    )
    if untrusted_extension_catalogs:
        raise ValidationError(
            "Untrusted extension-pack catalogs are available but not allowed for sync: "
            + ", ".join(untrusted_extension_catalogs)
        )

    trusted_entries = [entry for entry in manifest_entries if bool(entry.get("trusted", False))]
    seen_ids: dict[str, str] = {}
    seen_numbers: dict[int, str] = {}
    seen_paths: dict[str, str] = {}
    for entry in trusted_entries:
        entry_id = str(entry.get("id", ""))
        catalog_id = str(entry.get("catalog_id", ""))
        number = entry.get("number")
        target_path = str(entry.get("target_path", ""))
        origin = entry.get("origin")
        if origin not in {"ssot-origin", "extension-pack"}:
            raise ValidationError(f"Packaged {kind} manifest entry {entry_id} must use origin 'ssot-origin' or 'extension-pack'")
        if entry_id in seen_ids:
            raise ValidationError(
                f"Packaged {kind} id conflict: {entry_id} is present in both {seen_ids[entry_id]} and {catalog_id}"
            )
        if isinstance(number, int) and number in seen_numbers:
            raise ValidationError(
                f"Packaged {kind} number conflict: {number:04d} is present in both {seen_numbers[number]} and {catalog_id}"
            )
        if target_path and target_path in seen_paths:
            raise ValidationError(
                f"Packaged {kind} target_path conflict: {target_path} is present in both {seen_paths[target_path]} and {catalog_id}"
            )
        seen_ids[entry_id] = catalog_id
        if isinstance(number, int):
            seen_numbers[number] = catalog_id
        if target_path:
            seen_paths[target_path] = catalog_id
    return trusted_entries


def _existing_numbers(registry: dict[str, Any], kind: str) -> set[int]:
    return {
        row["number"]
        for row in registry.get(section_for_document_kind(kind), [])
        if isinstance(row, dict) and isinstance(row.get("number"), int)
    }


def _reservation_rows(registry: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    reservations = registry.get("document_id_reservations", default_document_id_reservations())
    rows = reservations.get(reservation_kind_key(kind), [])
    if not isinstance(rows, list):
        raise ValidationError(f"document_id_reservations.{reservation_kind_key(kind)} must be a list")
    return rows


def _reservation_for_number(registry: dict[str, Any], kind: str, number: int) -> dict[str, Any]:
    matches = [
        row
        for row in _reservation_rows(registry, kind)
        if isinstance(row.get("start"), int) and isinstance(row.get("end"), int) and row["start"] <= number <= row["end"]
    ]
    if len(matches) != 1:
        raise ValidationError(f"{_document_label(kind)} number {number} must belong to exactly one reservation")
    return matches[0]


def _ensure_assignable_number(
    registry: dict[str, Any],
    kind: str,
    number: int,
    *,
    allow_non_assignable: bool = False,
) -> None:
    reservation = _reservation_for_number(registry, kind, number)
    if not allow_non_assignable and not reservation.get("assignable_by_repo"):
        raise ValidationError(
            f"{_document_label(kind)} number {number} belongs to non-assignable reservation owned by {reservation.get('owner')}"
        )
    if number in _existing_numbers(registry, kind):
        raise ValidationError(f"{_document_label(kind)} number already exists: {number}")


def _allocate_number(registry: dict[str, Any], kind: str, reserve_range: str | None) -> int:
    used = _existing_numbers(registry, kind)
    candidates = []
    for row in _reservation_rows(registry, kind):
        if not row.get("assignable_by_repo"):
            continue
        if reserve_range is not None and row.get("owner") != reserve_range:
            continue
        if isinstance(row.get("start"), int) and isinstance(row.get("end"), int):
            candidates.append(row)
    candidates.sort(key=lambda row: (row["start"], row["end"], row.get("owner", "")))

    if reserve_range is not None and not candidates:
        raise ValidationError(f"Unknown assignable {kind} reservation: {reserve_range}")

    for reservation in candidates:
        for number in range(reservation["start"], reservation["end"] + 1):
            if number not in used:
                return number

    raise ValidationError(f"No available {_document_label(kind)} numbers remain in assignable reservations")


def _validate_and_save(registry_path: Path, repo_root: Path, registry: dict[str, Any], action: str) -> dict[str, Any]:
    report = validate_registry_document(registry, registry_path, repo_root)
    if not report["passed"]:
        detail = "; ".join(report["failures"])
        raise ValidationError(f"Registry validation failed after {action}: {detail}")
    save_registry(registry_path, registry)
    from .config import run_repo_automation

    return {
        "validation": report,
        "automation": run_repo_automation(repo_root),
    }


def load_document_payload_for_row(repo_root: Path, row: dict[str, Any], kind: str) -> dict[str, Any]:
    from .document_catalog import managed_document_path

    payload = normalize_document_payload(kind, load_document_yaml(managed_document_path(repo_root, row)))
    validate_document_payload(kind, payload, expected_row=row)
    return payload


def list_documents(path: str | Path, kind: str, ids: list[str] | None = None) -> list[dict[str, Any]]:
    _registry_path, _repo_root, registry = load_registry(path)
    if ids is None:
        section = section_for_document_kind(kind)
        return sorted((deepcopy(row) for row in records(registry.get(section, []))), key=lambda row: (row["number"], row["id"]))

    lookup = _row_lookup(registry, kind)
    requested_ids = list(dict.fromkeys(ids))
    missing = sorted(document_id for document_id in requested_ids if document_id not in lookup)
    if missing:
        raise ValueError(f"Unknown {_document_label(kind)} ids: {', '.join(missing)}")
    return sorted((deepcopy(lookup[document_id]) for document_id in requested_ids), key=lambda row: (row["number"], row["id"]))


def get_document(path: str | Path, kind: str, document_id: str) -> dict[str, Any]:
    _registry_path, _repo_root, registry = load_registry(path)
    try:
        return deepcopy(_row_lookup(registry, kind)[document_id])
    except KeyError as exc:
        raise ValueError(f"Unknown {_document_label(kind)} id: {document_id}") from exc


def create_document(
    path: str | Path,
    kind: str,
    *,
    title: str,
    slug: str,
    body: str | None = None,
    body_file: str | Path | None = None,
    number: int | None = None,
    origin: str = "repo-local",
    reserve_range: str | None = None,
    status: str | None = None,
    note: str | None = None,
    spec_kind: str | None = None,
    adr_ids: list[str] | None = None,
) -> dict[str, Any]:
    if origin not in DOCUMENT_ORIGINS:
        raise ValidationError(f"Unsupported origin '{origin}' for {_document_label(kind)} creation")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError(f"{_document_label(kind)} title must be a non-empty string")
    if not isinstance(slug, str) or DOCUMENT_SLUG_PATTERN.match(slug) is None:
        raise ValidationError(f"{_document_label(kind)} slug must match ^[a-z0-9]+(?:-[a-z0-9]+)*$")
    if status is not None:
        validate_create_status(status)
    if kind == "spec" and spec_kind is not None and spec_kind not in SPEC_KINDS:
        raise ValidationError(f"Spec kind must be one of {sorted(SPEC_KINDS)}")
    if kind != "spec" and adr_ids is not None:
        raise ValidationError(f"{_document_label(kind)} does not support adr_ids")

    registry_path, repo_root, registry = load_registry(path)
    repo_kind = _repo_kind(registry)
    if repo_kind == "repo-local" and origin != "repo-local":
        raise ValidationError(f"Repo-local repositories may only create repo-local {_document_label(kind)} rows")
    if repo_kind in {"ssot-core", "ssot-origin"} and origin not in {"ssot-core", "ssot-origin"}:
        raise ValidationError(f"{repo_kind} repositories may only create ssot-core or ssot-origin {_document_label(kind)} rows")
    if repo_kind == "extension-pack" and origin != "extension-pack":
        raise ValidationError(f"extension-pack repositories may only create extension-pack {_document_label(kind)} rows")
    if number is None:
        if repo_kind in {"ssot-core", "ssot-origin"} and origin in {"ssot-core", "ssot-origin"}:
            raise ValidationError(f"{repo_kind} {_document_label(kind)} creation for {origin} requires an explicit --number")
        if repo_kind == "extension-pack" and origin == "extension-pack":
            raise ValidationError(f"extension-pack {_document_label(kind)} creation for {origin} requires an explicit --number")
        number = _allocate_number(registry, kind, reserve_range)
    else:
        _ensure_assignable_number(
            registry,
            kind,
            number,
            allow_non_assignable=repo_kind in {"ssot-core", "ssot-origin", "extension-pack"}
            and origin in {"ssot-core", "ssot-origin", "extension-pack"},
        )
    reservation = _reservation_for_number(registry, kind, number)
    if origin in {"ssot-core", "ssot-origin"} and reservation.get("owner") != origin:
        raise ValidationError(
            f"{_document_label(kind)} number {number} must use reservation owned by {origin}; got {reservation.get('owner')}"
        )
    if origin == "extension-pack" and not is_extension_pack_reservation_owner(reservation.get("owner")):
        raise ValidationError(
            f"{_document_label(kind)} number {number} must use reservation owned by {EXTENSION_PACK_RESERVATION_PREFIX}<catalog-id>; got {reservation.get('owner')}"
        )

    authored_payload = _resolve_authored_payload(kind, title=title, body=body, body_file=body_file, require_one=True)
    authored_payload = _apply_spec_adr_ids(authored_payload, adr_ids) if kind == "spec" else authored_payload
    provisional = _build_authored_row(
        registry,
        kind,
        number=number,
        slug=slug,
        title=title,
        content_sha256="0" * 64,
        origin=origin,
        status=status,
        note=note,
        spec_kind=spec_kind,
        adr_ids=authored_payload.get("adr_ids") if kind == "spec" else None,
    )
    content_sha256 = _write_document(repo_root, provisional, authored_payload, kind)
    row = _build_authored_row(
        registry,
        kind,
        number=number,
        slug=slug,
        title=title,
        content_sha256=content_sha256,
        origin=origin,
        status=status,
        note=note,
        spec_kind=spec_kind,
        adr_ids=authored_payload.get("adr_ids") if kind == "spec" else None,
    )

    section = section_for_document_kind(kind)
    records(registry[section]).append(row)
    _sort_document_rows(registry, kind)
    mutation = _validate_and_save(registry_path, repo_root, registry, f"creating {kind} {row['id']}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section,
        "document": deepcopy(row),
        **mutation,
    }


def update_document(
    path: str | Path,
    kind: str,
    document_id: str,
    *,
    title: str | None = None,
    body: str | None = None,
    body_file: str | Path | None = None,
    status: str | None = None,
    note: str | None = None,
    spec_kind: str | None = None,
    adr_ids: list[str] | None = None,
) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    lookup = _row_lookup(registry, kind)
    try:
        row = lookup[document_id]
    except KeyError as exc:
        raise ValueError(f"Unknown {_document_label(kind)} id: {document_id}") from exc

    assert_mutable_document(row, label=_document_label(kind), document_id=document_id)
    if title is not None and not title.strip():
        raise ValidationError(f"{_document_label(kind)} title must be a non-empty string")
    if status is not None and status not in DOCUMENT_STATUSES:
        raise ValidationError(f"{_document_label(kind)} status must be one of {list(DOCUMENT_STATUSES)}")
    if kind == "spec" and spec_kind is not None and spec_kind not in SPEC_KINDS:
        raise ValidationError(f"Spec kind must be one of {sorted(SPEC_KINDS)}")
    if kind != "spec" and adr_ids is not None:
        raise ValidationError(f"{_document_label(kind)} does not support adr_ids")

    if title is not None:
        row["title"] = title
    if status is not None:
        apply_status_transition(row, new_status=status, note=note)
    elif note is not None:
        append_status_note(row, status=row.get("status", "draft"), note=note)
    if kind == "spec" and spec_kind is not None:
        row["kind"] = spec_kind
    if kind == "spec" and adr_ids is not None:
        row["adr_ids"] = list(adr_ids)

    if body is not None and body_file is not None:
        raise ValidationError(f"{_document_label(kind)} accepts only one of body or body_file")
    if body_file is not None:
        authored_payload = _load_authored_payload(kind, body_file)
    elif body is not None:
        authored_payload = _inline_body_payload(kind, title=row["title"], body=body)
    else:
        authored_payload = normalize_document_payload(kind, load_document_yaml(repo_root / row["path"]))
    if kind == "spec":
        authored_payload = _apply_spec_adr_ids(authored_payload, row.get("adr_ids", []))

    row["content_sha256"] = _write_document(repo_root, row, authored_payload, kind)
    row["package_version"] = record(registry.get("tooling", {})).get("ssot_registry_version", __version__)
    _sort_document_rows(registry, kind)
    mutation = _validate_and_save(registry_path, repo_root, registry, f"updating {kind} {document_id}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section_for_document_kind(kind),
        "document": deepcopy(row),
        **mutation,
    }


def add_spec_adr_links(path: str | Path, spec_id: str, adr_ids: list[str]) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    try:
        row = _row_lookup(registry, "spec")[spec_id]
    except KeyError as exc:
        raise ValueError(f"Unknown spec id: {spec_id}") from exc

    assert_mutable_document(row, label="spec", document_id=spec_id)
    current = list(row.get("adr_ids", []))
    for adr_id in adr_ids:
        if adr_id not in current:
            current.append(adr_id)
    row["adr_ids"] = current
    payload = normalize_document_payload("spec", load_document_yaml(repo_root / row["path"]))
    payload = _apply_spec_adr_ids(payload, current)
    row["content_sha256"] = _write_document(repo_root, row, payload, "spec")
    row["package_version"] = record(registry.get("tooling", {})).get("ssot_registry_version", __version__)
    _sort_document_rows(registry, "spec")
    mutation = _validate_and_save(registry_path, repo_root, registry, f"linking spec {spec_id}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section_for_document_kind("spec"),
        "document": deepcopy(row),
        **mutation,
    }


def remove_spec_adr_links(path: str | Path, spec_id: str, adr_ids: list[str]) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    try:
        row = _row_lookup(registry, "spec")[spec_id]
    except KeyError as exc:
        raise ValueError(f"Unknown spec id: {spec_id}") from exc

    assert_mutable_document(row, label="spec", document_id=spec_id)
    row["adr_ids"] = [adr_id for adr_id in row.get("adr_ids", []) if adr_id not in set(adr_ids)]
    payload = normalize_document_payload("spec", load_document_yaml(repo_root / row["path"]))
    payload = _apply_spec_adr_ids(payload, row["adr_ids"])
    row["content_sha256"] = _write_document(repo_root, row, payload, "spec")
    row["package_version"] = record(registry.get("tooling", {})).get("ssot_registry_version", __version__)
    _sort_document_rows(registry, "spec")
    mutation = _validate_and_save(registry_path, repo_root, registry, f"unlinking spec {spec_id}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section_for_document_kind("spec"),
        "document": deepcopy(row),
        **mutation,
    }


def delete_document(path: str | Path, kind: str, document_id: str) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    section = section_for_document_kind(kind)
    lookup = _row_lookup(registry, kind)
    try:
        row = lookup[document_id]
    except KeyError as exc:
        raise ValueError(f"Unknown {_document_label(kind)} id: {document_id}") from exc

    reservation = _reservation_for_number(registry, kind, row["number"])
    if row.get("immutable") or not reservation.get("deletable"):
        raise ValidationError(f"{_document_label(kind)} {document_id} is immutable and cannot be deleted")

    candidate = deepcopy(registry)
    candidate[section] = [entry for entry in records(candidate.get(section, [])) if entry.get("id") != document_id]
    report = validate_registry_document(candidate, registry_path, repo_root)
    if not report["passed"]:
        detail = "; ".join(report["failures"])
        raise ValidationError(f"Registry validation failed after deleting {kind} {document_id}: {detail}")

    target = repo_root / row["path"]
    if target.exists():
        target.unlink()

    registry[section] = candidate[section]
    save_registry(registry_path, registry)
    from .config import run_repo_automation

    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section,
        "deleted_id": document_id,
        "automation": run_repo_automation(repo_root),
    }


def set_document_status(
    path: str | Path,
    kind: str,
    document_id: str,
    *,
    status: str,
    note: str | None = None,
) -> dict[str, Any]:
    return update_document(path, kind, document_id, status=status, note=note)


def supersede_documents(
    path: str | Path,
    kind: str,
    source_id: str,
    *,
    supersedes: list[str],
    note: str | None = None,
) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    section = section_for_document_kind(kind)
    rows = _row_lookup(registry, kind)
    apply_supersession(rows, source_id=source_id, target_ids=supersedes, label=_document_label(kind), note=note)
    for document_id in [source_id, *supersedes]:
        rows[document_id]["content_sha256"] = _rewrite_document_from_existing_payload(repo_root, rows[document_id], kind)
        rows[document_id]["package_version"] = record(registry.get("tooling", {})).get("ssot_registry_version", __version__)
    _sort_document_rows(registry, kind)
    mutation = _validate_and_save(registry_path, repo_root, registry, f"superseding {kind} {source_id}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section,
        "document": deepcopy(rows[source_id]),
        **mutation,
    }


def _sync_manifest_document(
    registry: dict[str, Any],
    repo_root: Path,
    kind: str,
    manifest_entry: dict[str, Any],
    lookup: dict[str, dict[str, Any]],
) -> tuple[str, str]:
    expected_row = _manifest_row_to_registry_row(registry, kind, manifest_entry)
    document_id = expected_row["id"]
    current = lookup.get(document_id)
    if current is None:
        for row in registry.get(section_for_document_kind(kind), []):
            if row.get("number") == expected_row["number"] and row.get("id") != document_id:
                raise ValidationError(
                    f"Cannot sync {document_id}; number {expected_row['number']} is already used by {row.get('id')}"
                )
        payload = read_manifest_document_bytes(kind, manifest_entry)
        target = repo_root / expected_row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        authored_payload = normalize_document_payload(
            kind,
            load_document_text(payload.decode("utf-8-sig"), source=f"packaged:{manifest_entry['filename']}"),
        )
        rendered = dump_document_text(
            build_document_payload(kind, expected_row, document_body_from_payload(kind, authored_payload)),
            target,
        )
        target.write_text(rendered, encoding="utf-8", newline="\n")
        expected_row["content_sha256"] = sha256_normalized_text_path(target)
        registry[section_for_document_kind(kind)].append(expected_row)
        lookup[document_id] = expected_row
        return "created", document_id

    for field_name in ("number", "slug", "path", "origin", "managed", "immutable"):
        if current.get(field_name) != expected_row.get(field_name):
            raise ValidationError(
                f"Cannot sync {document_id}; field {field_name} was locally modified from {expected_row.get(field_name)} to {current.get(field_name)}"
            )

    payload = read_manifest_document_bytes(kind, manifest_entry)
    target = repo_root / expected_row["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    actual_hash = sha256_normalized_text_path(target) if target.exists() else None
    needs_write = (
        actual_hash != expected_row["content_sha256"]
        or current.get("content_sha256") != expected_row["content_sha256"]
        or current.get("package_version") != expected_row["package_version"]
        or current.get("title") != expected_row["title"]
        or current.get("status") != expected_row["status"]
        or current.get("supersedes") != expected_row["supersedes"]
        or current.get("superseded_by") != expected_row["superseded_by"]
        or current.get("status_notes") != expected_row["status_notes"]
        or (kind == "spec" and current.get("kind") != expected_row["kind"])
        or (kind == "spec" and current.get("adr_ids") != expected_row["adr_ids"])
    )
    if needs_write:
        authored_payload = normalize_document_payload(
            kind,
            load_document_text(payload.decode("utf-8-sig"), source=f"packaged:{manifest_entry['filename']}"),
        )
        rendered = dump_document_text(
            build_document_payload(kind, expected_row, document_body_from_payload(kind, authored_payload)),
            target,
        )
        target.write_text(rendered, encoding="utf-8", newline="\n")
        expected_row["content_sha256"] = sha256_normalized_text_path(target)
        current.clear()
        current.update(expected_row)
        return "updated", document_id

    current.update(expected_row)
    return "unchanged", document_id


def sync_documents_in_memory(registry: dict[str, Any], repo_root: Path, kind: str) -> dict[str, list[str]]:
    section = section_for_document_kind(kind)
    lookup = _row_lookup(registry, kind)
    summary: dict[str, list[str]] = {"created": [], "updated": [], "unchanged": []}

    for manifest_entry in _packaged_manifest_entries(kind):
        if not schema_version_meets_minimum(registry.get("schema_version", 0), manifest_entry.get("minimum_schema_version", 0)):
            continue
        outcome, document_id = _sync_manifest_document(registry, repo_root, kind, manifest_entry, lookup)
        summary[outcome].append(document_id)

    _sort_document_rows(registry, kind)
    if section not in registry:
        registry[section] = []
    return summary


def sync_documents(path: str | Path, kind: str) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    if record(registry.get("repo", {})).get("managed_docs") is not None:
        raise ValidationError("Run docs sync to update documents for a catalog-backed registry")
    section = section_for_document_kind(kind)
    if _repo_kind(registry) in {"ssot-core", "ssot-origin", "extension-pack"}:
        return {
            "passed": True,
            "registry_path": registry_path.as_posix(),
            "section": section,
            "created": [],
            "updated": [],
            "unchanged": [],
            "skipped": True,
        }
    summary = sync_documents_in_memory(registry, repo_root, kind)
    _validate_and_save(registry_path, repo_root, registry, f"syncing {kind} documents")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "section": section,
        **summary,
    }


def repair_document_hashes(path: str | Path, ids: list[str]) -> dict[str, Any]:
    if not ids:
        raise ValidationError("At least one ADR or SPEC id is required")

    registry_path, repo_root, registry = load_registry(path)
    lookups = {
        "adr": _row_lookup(registry, "adr"),
        "spec": _row_lookup(registry, "spec"),
    }
    repaired: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for document_id in ids:
        if document_id in seen_ids:
            continue
        seen_ids.add(document_id)
        if document_id.startswith("adr:"):
            kind = "adr"
        elif document_id.startswith("spc:"):
            kind = "spec"
        else:
            raise ValidationError(f"Unsupported document id for hash repair: {document_id}")

        row = lookups[kind].get(document_id)
        if row is None:
            raise ValueError(f"Unknown {_document_label(kind)} id: {document_id}")
        if row.get("origin") != "repo-local" or row.get("managed") is not False or row.get("immutable") is not False:
            raise ValidationError(f"{_document_label(kind)} {document_id} hash repair only supports mutable repo-local documents")

        target = repo_root / row["path"]
        if not target.exists():
            raise ValidationError(f"{_document_label(kind)} {document_id} document path does not exist: {row['path']}")

        payload = normalize_document_payload(kind, load_document_yaml(target))
        validate_document_payload(kind, payload, expected_row=row)
        previous_hash = row["content_sha256"]
        current_hash = sha256_normalized_text_path(target)
        row["content_sha256"] = current_hash
        repaired.append(
            {
                "id": document_id,
                "kind": kind,
                "path": row["path"],
                "previous_content_sha256": previous_hash,
                "content_sha256": current_hash,
            }
        )

    _sort_document_rows(registry, "adr")
    _sort_document_rows(registry, "spec")
    mutation = _validate_and_save(registry_path, repo_root, registry, "repairing document hashes")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "repaired": repaired,
        **mutation,
    }


def sync_all_documents(path: str | Path) -> dict[str, Any]:
    adr_result = sync_documents(path, "adr")
    spec_result = sync_documents(path, "spec")
    return {
        "passed": True,
        "registry_path": adr_result["registry_path"],
        "adr": {key: adr_result[key] for key in ("created", "updated", "unchanged")},
        "spec": {key: spec_result[key] for key in ("created", "updated", "unchanged")},
    }


def create_document_reservation(path: str | Path, kind: str, *, name: str, start: int, end: int) -> dict[str, Any]:
    registry_path, repo_root, registry = load_registry(path)
    row: dict[str, object] = {
        "owner": name,
        "start": start,
        "end": end,
        "immutable": False,
        "deletable": True,
        "assignable_by_repo": True,
    }
    records(record(registry["document_id_reservations"])[reservation_kind_key(kind)]).append(row)
    mutation = _validate_and_save(registry_path, repo_root, registry, f"creating {kind} reservation {name}")
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "kind": kind,
        "reservation": deepcopy(row),
        **mutation,
    }


def list_document_reservations(path: str | Path, kind: str) -> dict[str, Any]:
    registry_path, _repo_root, registry = load_registry(path)
    reservations = sorted(
        (deepcopy(row) for row in _reservation_rows(registry, kind)),
        key=lambda row: (row["start"], row["end"], row["owner"]),
    )
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "kind": kind,
        "count": len(reservations),
        "reservations": reservations,
    }
