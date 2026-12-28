from __future__ import annotations

from pathlib import Path
from typing import Any

from ssot_contracts.values import record, records, string, strings

from ssot_registry.guards.certification import (
    evaluate_release_certification_guard,
    release_boundary_ids,
)
from ssot_registry.guards.promotion import evaluate_release_promotion_guard
from ssot_registry.guards.publication import evaluate_release_publication_guard
from ssot_registry.model.enums import CLAIM_STATUS_RANK
from ssot_registry.reports.certification_report import build_certification_report
from ssot_registry.snapshots.published_snapshot import build_published_snapshot
from ssot_registry.snapshots.release_snapshot import build_release_snapshot
from ssot_registry.util.errors import GuardError, ValidationError
from ssot_registry.util.jsonio import save_json
from ssot_registry.validators.identity import build_index

from .document_proof import verify_release_documents
from .load import load_registry
from .profile_eval import evaluate_profile
from .profile_resolution import resolve_boundary_feature_ids
from .save import save_registry
from .validate import validate_registry, validate_registry_document
from .workspace import serialized_workspace_write
from .workspace_proof import (
    persist_certification,
    prepare_certification,
    verify_delivery,
)


def _selected_release_id(registry: dict[str, object], release_id: str | None) -> str:
    return release_id or string(record(registry["program"])["active_release_id"])


def _entity_lookup(registry: dict[str, object], section: str) -> dict[str, dict[str, object]]:
    return {string(row["id"]): row for row in records(registry[section])}


def _release_boundaries(release: dict[str, object], boundary_lookup: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    return [boundary_lookup[boundary_id] for boundary_id in release_boundary_ids(release)]


def _propagate_release_certification_feedback(
    registry: dict[str, object],
    *,
    release_id: str,
) -> None:
    release_lookup = _entity_lookup(registry, "releases")
    claim_lookup = _entity_lookup(registry, "claims")
    evidence_lookup = _entity_lookup(registry, "evidence")
    release = release_lookup[release_id]
    boundary_ids = release_boundary_ids(release)
    boundary_id = boundary_ids[0] if boundary_ids else None
    release_evidence_ids = set(strings(release.get("evidence_ids", [])))
    for claim_id in strings(release.get("claim_ids", [])):
        claim = claim_lookup.get(claim_id)
        if claim is None:
            continue
        release_evidence_ids.update(strings(claim.get("evidence_ids", [])))

    for evidence_id in sorted(release_evidence_ids):
        evidence = evidence_lookup.get(evidence_id)
        if evidence is None:
            continue
        release_context = evidence.get("release_context")
        if not isinstance(release_context, dict):
            release_context = {}
        release_context.update(
            {
                "release_id": release_id,
                "boundary_id": boundary_id,
                "boundary_ids": boundary_ids,
                "verification_report_result": "certified",
                "blocking_issue_result": "clear",
                "blocking_risk_result": "clear",
            }
        )
        evidence["release_context"] = release_context


@serialized_workspace_write
def certify_release(
    path: str | Path, release_id: str | None = None, write_report: bool = False,
    *, proof_context: dict[str, Any] | None = None,
) -> dict[str, object]:
    registry_path, repo_root, registry = load_registry(path)
    preflight = validate_registry(registry_path)
    if not preflight["passed"]:
        raise ValidationError("Registry validation failed; release certification refused")

    index = build_index(registry, [])
    selected_release_id = _selected_release_id(registry, release_id)
    certification = evaluate_release_certification_guard(registry, index, selected_release_id)
    release = index["releases"].get(selected_release_id)
    if release is not None:
        certification["frozen_documents"] = verify_release_documents(repo_root, registry, release_boundary_ids(release))
    report = build_certification_report(registry, registry_path.as_posix(), certification)

    if write_report:
        save_json(repo_root / ".ssot" / "reports" / "certification.report.json", report)

    if not certification["passed"]:
        raise GuardError("; ".join(strings(certification["failures"])))

    release = _entity_lookup(registry, "releases")[selected_release_id]
    proof = prepare_certification(repo_root, registry, release, certification, proof_context)
    if proof is not None:
        digest, bundle = proof
        release["workspace_certification_digest"] = digest
    release["status"] = "certified"
    claims = _entity_lookup(registry, "claims")
    for claim_id in strings(release.get("claim_ids", [])):
        if claim_id in claims and CLAIM_STATUS_RANK[string(claims[claim_id]["status"])] < CLAIM_STATUS_RANK["certified"]:
            claims[claim_id]["status"] = "certified"
    _propagate_release_certification_feedback(registry, release_id=selected_release_id)

    postflight = validate_registry_document(registry, registry_path, repo_root)
    if not postflight["passed"]:
        raise ValidationError("Registry validation failed after certification")

    proof_path = persist_certification(repo_root, digest, bundle) if proof is not None else None
    save_registry(registry_path, registry, workspace_lifecycle=True)
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "release_id": selected_release_id,
        "report_path": (repo_root / ".ssot" / "reports" / "certification.report.json").as_posix() if write_report else None,
        "certification": certification,
        **({"certification_digest": f"sha256:{digest}", "proof_path": proof_path.as_posix()} if proof_path else {}),
    }


@serialized_workspace_write
def promote_release(path: str | Path, release_id: str | None = None, *, receipts: list[Any] | None = None) -> dict[str, object]:
    registry_path, repo_root, registry = load_registry(path)
    preflight = validate_registry(registry_path)
    if not preflight["passed"]:
        raise ValidationError("Registry validation failed; release promotion refused")

    index = build_index(registry, [])
    selected_release_id = _selected_release_id(registry, release_id)
    promotion = evaluate_release_promotion_guard(registry, index, selected_release_id)
    if not promotion["passed"]:
        raise GuardError("; ".join(strings(promotion["failures"])))

    release_lookup = _entity_lookup(registry, "releases")
    claim_lookup = _entity_lookup(registry, "claims")
    test_lookup = _entity_lookup(registry, "tests")
    evidence_lookup = _entity_lookup(registry, "evidence")
    feature_lookup = _entity_lookup(registry, "features")
    boundary_lookup = _entity_lookup(registry, "boundaries")

    release = release_lookup[selected_release_id]
    frozen_documents = verify_release_documents(repo_root, registry, release_boundary_ids(release))
    delivery = verify_delivery(repo_root, registry, release, "promote", receipts)
    boundaries = _release_boundaries(release, boundary_lookup)
    release["status"] = "promoted"
    for claim_id in strings(release.get("claim_ids", [])):
        if claim_id in claim_lookup and CLAIM_STATUS_RANK[string(claim_lookup[claim_id]["status"])] < CLAIM_STATUS_RANK["promoted"]:
            claim_lookup[claim_id]["status"] = "promoted"

    postflight = validate_registry_document(registry, registry_path, repo_root)
    if not postflight["passed"]:
        raise ValidationError("Registry validation failed after promotion")

    save_registry(registry_path, registry, workspace_lifecycle=True)

    release_claims = [claim_lookup[claim_id] for claim_id in strings(release.get("claim_ids", [])) if claim_id in claim_lookup]
    boundary_feature_ids = sorted({feature_id for boundary in boundaries for feature_id in resolve_boundary_feature_ids(boundary, index)})
    boundary_features = [feature_lookup[feature_id] for feature_id in boundary_feature_ids if feature_id in feature_lookup]
    boundary_profiles = [
        index["profiles"][profile_id]
        for boundary in boundaries
        for profile_id in strings(boundary.get("profile_ids", []))
        if profile_id in index["profiles"]
    ]
    profile_evaluations = [evaluate_profile(profile, index, record(registry.get("guard_policies", {}))) for profile in boundary_profiles]
    release_test_ids = sorted({test_id for claim in release_claims for test_id in strings(claim.get("test_ids", [])) if test_id in test_lookup})
    release_evidence_ids = sorted(
        set(strings(release.get("evidence_ids", []))) | {evidence_id for claim in release_claims for evidence_id in strings(claim.get("evidence_ids", []))}
    )
    release_tests = [test_lookup[test_id] for test_id in release_test_ids]
    release_evidence = [evidence_lookup[evidence_id] for evidence_id in release_evidence_ids if evidence_id in evidence_lookup]

    snapshot, output_path = build_release_snapshot(
        repo_root,
        registry_path,
        release,
        boundaries,
        boundary_features,
        boundary_profiles,
        profile_evaluations,
        release_claims,
        release_tests,
        release_evidence,
    )
    if frozen_documents:
        snapshot["frozen_documents"] = frozen_documents
    if delivery:
        snapshot["delivery_receipts"] = delivery
    save_json(output_path, snapshot)
    save_json(repo_root / ".ssot" / "reports" / "promotion.report.json", {
        "passed": True,
        "release_id": selected_release_id,
        "output_path": output_path.as_posix(),
    })

    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "release_id": selected_release_id,
        "output_path": output_path.as_posix(),
        "snapshot": snapshot["summary"],
    }


@serialized_workspace_write
def publish_release(path: str | Path, release_id: str | None = None, *, receipts: list[Any] | None = None) -> dict[str, object]:
    registry_path, repo_root, registry = load_registry(path)
    preflight = validate_registry(registry_path)
    if not preflight["passed"]:
        raise ValidationError("Registry validation failed; release publication refused")

    index = build_index(registry, [])
    selected_release_id = _selected_release_id(registry, release_id)
    publication = evaluate_release_publication_guard(registry, index, selected_release_id)
    if not publication["passed"]:
        raise GuardError("; ".join(strings(publication["failures"])))

    release_lookup = _entity_lookup(registry, "releases")
    claim_lookup = _entity_lookup(registry, "claims")
    evidence_lookup = _entity_lookup(registry, "evidence")
    boundary_lookup = _entity_lookup(registry, "boundaries")

    release = release_lookup[selected_release_id]
    frozen_documents = verify_release_documents(repo_root, registry, release_boundary_ids(release))
    delivery = verify_delivery(repo_root, registry, release, "publish", receipts)
    boundaries = _release_boundaries(release, boundary_lookup)
    release["status"] = "published"
    for claim_id in strings(release.get("claim_ids", [])):
        if claim_id in claim_lookup and CLAIM_STATUS_RANK[string(claim_lookup[claim_id]["status"])] < CLAIM_STATUS_RANK["published"]:
            claim_lookup[claim_id]["status"] = "published"

    postflight = validate_registry_document(registry, registry_path, repo_root)
    if not postflight["passed"]:
        raise ValidationError("Registry validation failed after publication")

    save_registry(registry_path, registry, workspace_lifecycle=True)

    claims = [claim_lookup[claim_id] for claim_id in strings(release.get("claim_ids", [])) if claim_id in claim_lookup]
    evidence_ids = sorted(set(strings(release.get("evidence_ids", []))) | {evidence_id for claim in claims for evidence_id in strings(claim.get("evidence_ids", []))})
    evidence = [evidence_lookup[evidence_id] for evidence_id in evidence_ids if evidence_id in evidence_lookup]
    snapshot, output_path = build_published_snapshot(
        repo_root,
        registry_path,
        release,
        boundaries,
        claims,
        evidence,
    )
    if frozen_documents:
        snapshot["frozen_documents"] = frozen_documents
    if delivery:
        snapshot["delivery_receipts"] = delivery
    save_json(output_path, snapshot)
    save_json(repo_root / ".ssot" / "reports" / "publication.report.json", {
        "passed": True,
        "release_id": selected_release_id,
        "output_path": output_path.as_posix(),
    })
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "release_id": selected_release_id,
        "output_path": output_path.as_posix(),
        "snapshot": snapshot["summary"],
    }


@serialized_workspace_write
def revoke_release(path: str | Path, release_id: str, reason: str) -> dict[str, object]:
    registry_path, repo_root, registry = load_registry(path)
    release_lookup = _entity_lookup(registry, "releases")
    if release_id not in release_lookup:
        raise ValueError(f"Unknown release id: {release_id}")

    release_lookup[release_id]["status"] = "revoked"
    postflight = validate_registry_document(registry, registry_path, repo_root)
    if not postflight["passed"]:
        raise ValidationError("Registry validation failed after revocation")

    save_registry(registry_path, registry, workspace_lifecycle=True)
    output_path = repo_root / ".ssot" / "releases" / release_id.replace(":", "__") / "revoked.snapshot.json"
    save_json(output_path, {
        "kind": "revoked_snapshot",
        "release_id": release_id,
        "reason": reason,
    })
    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "release_id": release_id,
        "output_path": output_path.as_posix(),
    }
