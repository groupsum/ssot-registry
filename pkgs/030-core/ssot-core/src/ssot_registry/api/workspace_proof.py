from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from ssot_contracts.workspace_formats import PROOF_SCHEMA_VERSION

from ssot_registry.guards.certification import release_boundary_ids
from ssot_registry.model.ids import is_normalized_id
from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jcs import load_jcs_json
from ssot_registry.util.jsonio import load_json, stable_json_dumps
from ssot_registry.util.registry_lock import write_json_atomic

from .document_catalog import _store_path, digest_bytes, digest_key, json_digest
from .document_proof import boundary_snapshot_path, verify_document_pins
from .workspace import Workspace, find_workspace, load_workspace


def _object_rows(value: object, keys: tuple[str, ...], label: str) -> list[dict[str, str]]:
    if not isinstance(value, list) or any(
        not isinstance(row, dict) or set(row) != set(keys)
        or any(not isinstance(row[key], str) or not row[key].strip() for key in keys)
        for row in value
    ):
        raise ValidationError(f"{label} must contain objects with {', '.join(keys)}")
    return value


def _qualified_id(value: str, prefix: str) -> bool:
    return value.startswith(prefix + ":") and is_normalized_id(value)


def parse_members(payload: dict[str, Any]) -> list[dict[str, str]]:
    rows = _object_rows(payload.get("members") if isinstance(payload, dict) else None,
                        ("registry_id", "boundary_id"), "Workspace boundary members")
    keys = {(row["registry_id"], row["boundary_id"]) for row in rows}
    if len(keys) != len(rows) or not all(_qualified_id(repo, "repo") and _qualified_id(boundary, "bnd") for repo, boundary in keys):
        raise ValidationError("Workspace boundary members must have unique qualified IDs")
    return rows


def parse_inputs(payload: dict[str, Any]) -> dict[str, Any]:
    components = _object_rows(payload.get("components") if isinstance(payload, dict) else None,
                              ("registry_id", "boundary_id", "release_id", "source_revision", "certification_digest"),
                              "Workspace release components")
    requirements = _object_rows(payload.get("delivery_requirements", []),
                                ("phase", "registry_id", "artifact_id", "destination", "issuer"), "Delivery requirements")
    parse_members({"members": [{"registry_id": row["registry_id"], "boundary_id": row["boundary_id"]} for row in components]})
    for row in components:
        if not _qualified_id(row["release_id"], "rel"):
            raise ValidationError(f"Invalid child release ID: {row['release_id']}")
        digest_key(row["certification_digest"])
    identities = {tuple(row[key] for key in ("phase", "registry_id", "artifact_id", "destination")) for row in requirements}
    if len(identities) != len(requirements) or any(row["phase"] not in {"promote", "publish"} for row in requirements):
        raise ValidationError("Delivery requirements must have unique destinations per artifact and a valid phase")
    return {"workspace_components": components, "delivery_requirements": requirements}


def _workspace_for_root(root: Path) -> Workspace:
    workspace_path = find_workspace(root)
    if workspace_path is None or workspace_path != root.resolve():
        raise ValidationError("Composed boundaries and releases belong to the workspace root registry")
    return load_workspace(workspace_path)


def validate_workspace_rows(root: Path, index: dict[str, dict[str, Any]], failures: list[str]) -> None:
    try:
        for boundary in index["boundaries"].values():
            if "workspace_members" in boundary:
                workspace = _workspace_for_root(root)
                members = parse_members({"members": boundary["workspace_members"]})
                if any(row["registry_id"] == workspace.root_id or row["registry_id"] not in workspace.members for row in members):
                    raise ValidationError(f"Boundary {boundary['id']} must reference enrolled child registries")
        for release in index["releases"].values():
            if "workspace_certification_digest" in release:
                digest_key(release["workspace_certification_digest"])
            if "workspace_components" in release or "delivery_requirements" in release:
                workspace = _workspace_for_root(root)
                inputs = parse_inputs({"components": release.get("workspace_components", []),
                                       "delivery_requirements": release.get("delivery_requirements", [])})
                if any(row["registry_id"] == workspace.root_id or row["registry_id"] not in workspace.members
                       for row in inputs["workspace_components"]):
                    raise ValidationError(f"Release {release['id']} must reference enrolled child registries")
    except (ValidationError, ValueError, OSError) as exc:
        failures.append(str(exc))


def protect_workspace_rows(root: Path, previous: dict[str, Any], updated: dict[str, Any], *, lifecycle: bool) -> None:
    old_boundaries = {row["id"]: row for row in previous.get("boundaries", [])}
    new_boundaries = {row["id"]: row for row in updated["boundaries"]}
    for boundary_id, current in old_boundaries.items():
        candidate = new_boundaries.get(boundary_id)
        snapshot = boundary_snapshot_path(root, boundary_id)
        pinned = current.get("frozen") and snapshot.is_file() and "documents" in load_json(snapshot)
        if (pinned or (current.get("workspace_members") and current.get("frozen"))) and candidate != current:
            raise ValidationError(f"Frozen boundary {boundary_id} is immutable")
    for boundary_id, candidate in new_boundaries.items():
        if not lifecycle and candidate.get("workspace_members") and candidate.get("frozen") and candidate != old_boundaries.get(boundary_id):
            raise ValidationError("Use boundary freeze to pin a composed boundary")

    old_releases = {row["id"]: row for row in previous.get("releases", [])}
    new_releases = {row["id"]: row for row in updated["releases"]}
    for release_id, current in old_releases.items():
        certified = current.get("workspace_certification_digest") or (
            current.get("workspace_components") and current.get("status") not in {"draft", "candidate"}
        )
        if certified and new_releases.get(release_id) != current and not lifecycle:
            raise ValidationError(f"Certified workspace release {release_id} is immutable outside lifecycle operations")
    for release_id, candidate in new_releases.items():
        if lifecycle or candidate == old_releases.get(release_id):
            continue
        composed_scope = any(new_boundaries.get(key, {}).get("workspace_members") for key in release_boundary_ids(candidate))
        if candidate.get("workspace_certification_digest") or (
            (composed_scope or candidate.get("workspace_components") or candidate.get("delivery_requirements"))
            and candidate.get("status") not in {"draft", "candidate"}
        ):
            raise ValidationError("Use release certify, promote, publish or revoke for workspace transitions")


def _boundary_snapshot(root: Path, boundary_id: str) -> dict[str, Any]:
    path = boundary_snapshot_path(root, boundary_id)
    if not path.is_file():
        raise ValidationError(f"Missing frozen boundary snapshot {boundary_id} at {root}")
    snapshot = load_json(path)
    if snapshot.get("boundary", {}).get("id") != boundary_id or "documents" not in snapshot:
        raise ValidationError(f"Invalid or legacy frozen boundary snapshot {boundary_id} at {root}")
    return snapshot


def freeze_members(root: Path, boundary: dict[str, Any]) -> list[dict[str, str]]:
    members = parse_members({"members": boundary.get("workspace_members", [])})
    if not members:
        return []
    workspace = _workspace_for_root(root)
    pins = []
    for member in members:
        registry_id, boundary_id = member["registry_id"], member["boundary_id"]
        if registry_id == workspace.root_id:
            raise ValidationError("A composed boundary must reference a child registry")
        path, registry = workspace.registry(registry_id)
        current = next((row for row in registry["boundaries"] if row["id"] == boundary_id), None)
        if current is None or not current["frozen"] or current["status"] != "frozen":
            raise ValidationError(f"Child boundary {registry_id}/{boundary_id} must be frozen")
        child = path.parent.parent
        snapshot = _boundary_snapshot(child, boundary_id)
        if snapshot["boundary"] != current:
            raise ValidationError(f"Child boundary {registry_id}/{boundary_id} changed after freezing")
        verify_document_pins(child, registry, snapshot["documents"])
        pins.append({**member, "snapshot_digest": json_digest(snapshot)})
    return sorted(pins, key=lambda pin: (pin["registry_id"], pin["boundary_id"]))


def parse_context(payload: object) -> dict[str, Any]:
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("source_revision"), str)
        or not payload["source_revision"].strip()
        or not isinstance(payload.get("artifacts"), list)
        or not isinstance(payload.get("tested_components"), list)
    ):
        raise ValidationError("Proof context requires source_revision, artifacts and tested_components")
    artifact_ids = set()
    for row in payload["artifacts"]:
        if not isinstance(row, dict) or set(row) - {"artifact_id", "digest", "locator"}:
            raise ValidationError("Invalid proof context artifact")
        artifact_id = row.get("artifact_id")
        if not isinstance(artifact_id, str) or not artifact_id.strip() or artifact_id in artifact_ids:
            raise ValidationError("Artifact IDs in proof context must be unique and non-empty")
        digest_key(row.get("digest"))
        artifact_ids.add(artifact_id)
    seen = set()
    for row in payload["tested_components"]:
        if (
            not isinstance(row, dict)
            or set(row) != {"registry_id", "release_id", "source_revision", "artifact_digests"}
            or not all(isinstance(row[key], str) and row[key] for key in ("registry_id", "release_id", "source_revision"))
            or not isinstance(row["artifact_digests"], list)
        ):
            raise ValidationError("Invalid tested component in proof context")
        key = (row["registry_id"], row["release_id"])
        if key in seen:
            raise ValidationError(f"Duplicate tested component {key}")
        seen.add(key)
        for digest in row["artifact_digests"]:
            digest_key(digest)
    return payload


def _proof_path(root: Path, digest: str) -> Path:
    return _store_path(root, "certifications", f"{digest_key(digest)}.json")


def _read_proof(root: Path, release: dict[str, Any]) -> dict[str, Any]:
    digest = release.get("workspace_certification_digest", "")
    path = _proof_path(root, digest)
    if not path.is_file():
        raise ValidationError(f"Missing certification bundle {digest}")
    proof = load_json(path)
    if (not isinstance(proof, dict) or proof.get("schema_version") != PROOF_SCHEMA_VERSION
            or json_digest(proof) != digest_key(digest) or proof.get("release_id") != release["id"]):
        raise ValidationError(f"Certification bundle digest or identity mismatch: {digest}")
    return proof


def verify_owned_certification(root: Path, registry: dict[str, Any], release: dict[str, Any]) -> dict[str, Any] | None:
    if not release.get("workspace_certification_digest"):
        return None
    proof = _read_proof(root, release)
    expected = {boundary_id: json_digest(_boundary_snapshot(root, boundary_id)) for boundary_id in release_boundary_ids(release)}
    if proof.get("registry_id") != registry["repo"]["id"] or proof.get("boundary_snapshots") != expected:
        raise ValidationError(f"Frozen inputs changed for certification of {release['id']}")
    for relative, digest in proof.get("integration_evidence", {}).items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or digest_bytes(path.read_bytes()) != digest:
            raise ValidationError(f"Certified integration evidence changed: {relative}")
    return proof


def verify_components(root: Path, registry: dict[str, Any], release: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    pins = {}
    for boundary_id in release_boundary_ids(release):
        boundary = next((row for row in registry["boundaries"] if row["id"] == boundary_id), None)
        if boundary is None:
            raise ValidationError(f"Missing release boundary {boundary_id}")
        if boundary.get("workspace_members"):
            snapshot = _boundary_snapshot(root, boundary_id)
            current_pins = freeze_members(root, boundary)
            if snapshot.get("workspace_members") != current_pins:
                raise ValidationError(f"Child scope changed since root boundary {boundary_id} froze")
            pins.update({(row["registry_id"], row["boundary_id"]): row["snapshot_digest"] for row in current_pins})
    components = release.get("workspace_components", [])
    if set(pins) != {(row["registry_id"], row["boundary_id"]) for row in components}:
        raise ValidationError("Release components must exactly cover the frozen child boundaries")
    if not components:
        return {}
    workspace = _workspace_for_root(root)
    proofs = {}
    for component in components:
        registry_id, release_id, boundary_id = (component[key] for key in ("registry_id", "release_id", "boundary_id"))
        path, child = workspace.registry(registry_id)
        candidate = next((row for row in child["releases"] if row["id"] == release_id), None)
        if candidate is None or candidate["status"] not in {"certified", "promoted", "published"}:
            raise ValidationError(f"Required child release {registry_id}/{release_id} is missing, uncertified, or revoked")
        if candidate.get("workspace_certification_digest") != digest_key(component["certification_digest"]):
            raise ValidationError(f"Child certification changed: {registry_id}/{release_id}")
        proof = _read_proof(path.parent.parent, candidate)
        if (
            proof.get("registry_id") != registry_id
            or proof["boundary_snapshots"].get(boundary_id) != pins[(registry_id, boundary_id)]
            or proof["context"]["source_revision"] != component["source_revision"]
        ):
            raise ValidationError(f"Child certification does not cover the pinned source and boundary: {registry_id}/{release_id}")
        proofs[(registry_id, release_id)] = proof
    return proofs


def prepare_certification(
    root: Path, registry: dict[str, Any], release: dict[str, Any],
    certification: dict[str, Any], context: dict[str, Any] | None,
) -> tuple[str, dict[str, Any]] | None:
    proofs = verify_components(root, registry, release)
    if context is None:
        if proofs:
            raise ValidationError("A composed release requires a proof context file")
        return None
    context = parse_context(context)
    expected = {
        (repo, rel): (proof["context"]["source_revision"], {digest_key(item["digest"]) for item in proof["context"]["artifacts"]})
        for (repo, rel), proof in proofs.items()
    }
    tested = {
        (row["registry_id"], row["release_id"]): (row["source_revision"], {digest_key(item) for item in row["artifact_digests"]})
        for row in context["tested_components"]
    }
    if expected != tested:
        raise ValidationError("Integration proof context does not match the pinned component builds")
    integration_evidence = {}
    if proofs:
        evidence_ids = set(release.get("evidence_ids", []))
        observed = []
        for row in registry["evidence"]:
            if row["id"] not in evidence_ids or row.get("status") != "passed":
                continue
            path = (root / row["path"]).resolve()
            if path.is_dir():
                path = (path / "tested-components.json").resolve()
            if path.is_relative_to(root.resolve()) and path.is_file() and path.suffix == ".json":
                data = path.read_bytes()
                payload = load_jcs_json(data.decode("utf-8"), source=path.as_posix())
                if isinstance(payload, dict) and isinstance(payload.get("tested_components"), list):
                    observed.extend(payload["tested_components"])
                    integration_evidence[path.relative_to(root.resolve()).as_posix()] = digest_bytes(data)
        if any(row not in observed for row in context["tested_components"]):
            raise ValidationError("Verified integration evidence does not record the tested component builds")
    bundle = {
        "schema_version": PROOF_SCHEMA_VERSION, "registry_id": registry["repo"]["id"], "release_id": release["id"],
        "context": context, "boundary_snapshots": {
            boundary_id: json_digest(_boundary_snapshot(root, boundary_id))
            for boundary_id in release_boundary_ids(release)
        },
        "certification": certification, "integration_evidence": integration_evidence,
    }
    digest = json_digest(bundle)
    return digest, bundle


def persist_certification(root: Path, digest: str, bundle: dict[str, Any]) -> Path:
    path = _proof_path(root, digest)
    write_json_atomic(path, bundle)
    return path


def verify_delivery(
    root: Path, registry: dict[str, Any], release: dict[str, Any], phase: str, receipts: list[Any] | None,
) -> list[dict[str, Any]]:
    proofs = verify_components(root, registry, release)
    owned = verify_owned_certification(root, registry, release)
    requirements = [row for row in release.get("delivery_requirements", []) if row["phase"] == phase]
    if not requirements:
        return []
    if not isinstance(receipts, list):
        raise ValidationError(f"{phase} requires a receipts file containing a JSON array")
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise ValidationError("Delivery receipts require the ssot-core delivery extra") from exc
    issuers = load_json(root / ".ssot" / "receipt-issuers.json")
    root_ref = {"registry_id": registry["repo"]["id"], "release_id": release["id"]}
    if owned is not None:
        proofs[(root_ref["registry_id"], root_ref["release_id"])] = owned
    verified = []
    for requirement in requirements:
        candidates = [
            (component, artifact)
            for component, proof in proofs.items() if component[0] == requirement["registry_id"]
            for artifact in proof["context"]["artifacts"] if artifact["artifact_id"] == requirement["artifact_id"]
        ]
        if len(candidates) != 1:
            raise ValidationError(f"Delivery requirement must identify one pinned artifact: {requirement}")
        (repo, rel), artifact = candidates[0]
        expected = {
            "schema_version": "1", "phase": phase, "root_release": root_ref,
            "artifact_release": {"registry_id": repo, "release_id": rel}, "artifact_id": artifact["artifact_id"],
            "artifact_digest": artifact["digest"], "destination": requirement["destination"],
            "outcome": "succeeded", "issuer": requirement["issuer"],
        }
        for receipt in receipts:
            payload = receipt.get("payload", {}) if isinstance(receipt, dict) else {}
            if not isinstance(payload, dict) or not all(payload.get(key) == value for key, value in expected.items()):
                continue
            if not isinstance(payload.get("receipt_locator"), str) or not payload["receipt_locator"]:
                continue
            try:
                public = Ed25519PublicKey.from_public_bytes(base64.b64decode(issuers[requirement["issuer"]], validate=True))
                public.verify(base64.b64decode(receipt["signature"], validate=True), stable_json_dumps(payload).encode("utf-8"))
            except (KeyError, ValueError, TypeError, InvalidSignature) as exc:
                raise ValidationError(f"Invalid delivery receipt from {requirement['issuer']}") from exc
            verified.append(receipt)
            break
        else:
            raise ValidationError(f"Missing verified {phase} receipt for {artifact['artifact_id']} at {requirement['destination']}")
    return verified
