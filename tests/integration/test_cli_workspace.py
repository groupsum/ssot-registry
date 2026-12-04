from __future__ import annotations

import base64
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest

from ssot_registry.api import document_catalog as catalog
from ssot_registry.api import workspace_sync
from ssot_registry.api.document_proof import verify_frozen_documents
from ssot_registry.util.document_io import dump_document_text, load_document_text
from ssot_registry.util.jsonio import load_json, save_json, stable_json_dumps
from tests.helpers import FIXTURES_ROOT, run_cli, workspace_tempdir
from tests.integration.test_extension_pack_registry_lifecycle_cli_flags import _run_cli_with_package, _write_pack


def _cli(root: Path, *args: str, status: int = 0) -> dict:
    result = run_cli(*args, cwd=root)
    assert result.returncode == status, (args, result.stdout, result.stderr)
    return json.loads(result.stdout)


def _init_workspace(root: Path) -> None:
    _cli(root, "init", ".", "--repo-id", "repo:platform")
    assert _cli(root, "workspace", "init")["catalog_ready"]


def _child(root: Path, name: str, *, local: bool = False) -> Path:
    extra = ("--docs-mode", "local") if local else ()
    result = _cli(root, "init", f"services/{name}", "--repo-id", f"repo:{name}", *extra)
    assert result["docs_mode"] == ("local" if local else "shared")
    _cli(root, "workspace", "add", "--path", f"services/{name}")
    return Path(result["registry_path"])


def _revision(root: Path, text: str):
    original = catalog.current_catalogs(root)["builtin"]
    manifest = deepcopy(catalog.read_catalog(root, original, "builtin"))
    blobs = catalog.catalog_blobs(root, manifest)
    row = next(row for row in manifest["documents"]["specs"] if row["id"] == "spc:0600")
    document = load_document_text(blobs[row["content_sha256"]].decode(), source=row["path"])
    document["body"] += f"\n\n{text}"
    payload = dump_document_text(document, Path(row["path"])).encode()
    row["content_sha256"] = catalog.digest_bytes(payload)
    blobs[row["content_sha256"]] = payload
    manifest["source_revision"] = text
    return manifest, blobs


def test_workspace_cli_targets_and_reports() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        shared = _child(root, "identity")
        local = _child(root, "client", local=True)
        assert not (shared.parent / "catalog").exists()
        assert (local.parent / "catalog" / "objects").is_dir()
        assert _cli(root, "--registry", "root", "validate")["passed"]
        assert _cli(root, "--registry", "repo:identity", "spec", "get", "--id", "spc:0600")["id"] == "spc:0600"
        report = _cli(root, "--all-registries", "validate", "--write-report")
        assert set(report["registries"]) == {"repo:platform", "repo:identity", "repo:client"}
        assert Path(report["report_path"]).is_file()
        for command, name in (("registry", "registries"), ("graph", "nodes")):
            result = _cli(root, "--all-registries", command, "export", "--format", "json")
            assert name in load_json(result["output_path"])
        rejected = run_cli("--all-registries", "boundary", "freeze", cwd=root)
        assert rejected.returncode == 2
        preview = _cli(root, "--all-registries", "docs", "sync", "--dry-run")
        assert preview["dry_run"] and preview["passed"]
        assert _cli(root, "--all-registries", "docs", "sync")["passed"]


def test_interrupted_bulk_sync_resumes_original_revision_and_preserves_frozen_proof() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        child = root / "release-service"
        shutil.copytree(FIXTURES_ROOT / "repo_valid", child)
        _cli(child, "boundary", "update", ".", "--id", "bnd:2026q2.core", "--status", "draft", "--no-frozen")
        _cli(root, "workspace", "add", "--path", "release-service")
        _child(root, "zz-local", local=True)
        assert workspace_sync.sync_documents(root, all_registries=True)["passed"]
        _cli(root, "--registry", "repo:advanced-example", "feature", "link",
             "--id", "feat:rfc.9000.connection-migration", "--spec-ids", "spc:0600")
        frozen = _cli(root, "--registry", "repo:advanced-example", "boundary", "freeze", "--boundary-id", "bnd:2026q2.core")
        snapshot = Path(frozen["output_path"])
        snapshot_before = snapshot.read_bytes()
        pin = next(item for item in frozen["documents"] if item["document_id"] == "spc:0600")
        original = pin["catalog_digest"]
        candidate = _revision(root, "Revision B")
        digest_b = catalog.json_digest(candidate[0])
        digest_c = catalog.json_digest(_revision(root, "Revision C")[0])
        commit = workspace_sync._commit_member

        with patch.object(catalog, "builtin_catalog", return_value=candidate):
            preview = workspace_sync.sync_documents(root, all_registries=True, dry_run=True)
            assert preview["catalog_digest"] == f"sha256:{digest_b}"
            assert catalog.current_catalogs(root)["builtin"] == original

            def fail_child(workspace, member, *args):
                if member == "repo:zz-local":
                    assert catalog.current_catalogs(root)["builtin"] == digest_b
                    raise OSError("simulated interruption")
                return commit(workspace, member, *args)

            with patch.object(workspace_sync, "_commit_member", side_effect=fail_child):
                failed = workspace_sync.sync_documents(root, all_registries=True)
            assert not failed["passed"]
            assert failed["registries"]["repo:platform"]["status"] == "committed"
            assert failed["registries"]["repo:advanced-example"]["status"] == "committed"
            assert failed["registries"]["repo:zz-local"]["status"] == "failed"

        with patch.object(catalog, "builtin_catalog", side_effect=AssertionError(f"Do not adopt newer {digest_c}")):
            resumed = workspace_sync.sync_documents(root, all_registries=True)
        assert resumed["passed"] and resumed["resumed"]
        assert resumed["catalog_digest"] == f"sha256:{digest_b}"
        assert resumed["registries"]["repo:platform"]["status"] == "current"
        assert snapshot.read_bytes() == snapshot_before
        certification = _cli(root, "--registry", "repo:advanced-example", "release", "certify", "--release-id", "rel:1.2.0")
        assert pin in certification["certification"]["frozen_documents"]["bnd:2026q2.core"]
        assert catalog.current_catalogs(root)["builtin"] != pin["catalog_digest"]
        verified = _cli(root, "--registry", "repo:advanced-example", "release", "verify-local", "--release-id", "rel:1.2.0")
        assert verified["passed"] and pin in verified["frozen_documents"]["bnd:2026q2.core"]

        old_blob = catalog.catalog_dir(child) / "objects" / f"{pin['digest']}.blob"
        old_blob.write_bytes(b"corrupted old document")
        verification = _cli(root, "--registry", "repo:advanced-example", "release", "verify-local",
                            "--release-id", "rel:1.2.0", status=1)
        assert any("Frozen document spc:0600" in error for error in verification["failures"])


def test_bulk_sync_preflight_preserves_all_registries_when_frozen_input_is_missing() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        child = _child(root, "identity")
        _cli(root, "--registry", "repo:identity", "feature", "create", "--id", "feat:sample", "--title", "Sample",
             "--spec-ids", "spc:0600")
        _cli(root, "--registry", "repo:identity", "boundary", "create", "--id", "bnd:sample", "--title", "Sample",
             "--feature-ids", "feat:sample")
        frozen = _cli(root, "--registry", "repo:identity", "boundary", "freeze", "--boundary-id", "bnd:sample")
        missing = next(pin["digest"] for pin in frozen["documents"] if pin["document_id"] == "spc:0600")
        candidate = _revision(root, "Revision B")
        with patch.object(catalog, "builtin_catalog", return_value=candidate):
            assert workspace_sync.sync_documents(root, all_registries=True)["passed"]
        _cli(root, "--registry", "repo:identity", "docs", "set-mode", "--mode", "local", "--apply")
        with workspace_tempdir() as offline:
            standalone = Path(offline) / "identity"
            shutil.copytree(child.parent.parent, standalone)
            assert _cli(standalone, "validate")["passed"]
            pins = verify_frozen_documents(standalone, load_json(standalone / ".ssot" / "registry.json"))
            assert any(pin["digest"] == missing for pin in pins)
        _cli(root, "--registry", "repo:identity", "docs", "set-mode", "--mode", "shared", "--apply")
        candidate = _revision(root, "Revision C")
        (catalog.catalog_dir(root) / "objects" / f"{missing}.blob").unlink()
        root_before = (root / ".ssot" / "registry.json").read_bytes()
        child_before = child.read_bytes()
        pointer_before = catalog.current_catalogs(root)
        with patch.object(catalog, "builtin_catalog", return_value=candidate):
            blocked = workspace_sync.sync_documents(root, all_registries=True)
        assert not blocked["passed"]
        assert blocked["registries"]["repo:identity"]["status"] == "blocked"
        assert "Frozen document spc:0600" in blocked["registries"]["repo:identity"]["error"]
        assert (root / ".ssot" / "registry.json").read_bytes() == root_before
        assert child.read_bytes() == child_before
        assert catalog.current_catalogs(root) == pointer_before


def test_bulk_sync_recovers_dead_process_locks() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        pending = _child(root, "identity")
        script = """
import os
from pathlib import Path
import sys
from unittest.mock import patch
from ssot_registry.api import workspace_sync as ws
from ssot_registry.api import document_catalog as catalog
from tests.integration.test_cli_workspace import _revision

root = Path(sys.argv[1])
revision = _revision(root, "After crash")
commit = ws._commit_member

def interrupt(workspace, member, *args):
    if member != workspace.root_id:
        os._exit(77)
    commit(workspace, member, *args)

with patch.object(catalog, "builtin_catalog", return_value=revision), patch.object(ws, "_commit_member", interrupt):
    ws.sync_documents(root, all_registries=True)
"""
        original_child = pending.read_bytes()
        process = subprocess.run([sys.executable, "-c", script, str(root)], capture_output=True, text=True, check=False)
        assert process.returncode == 77, process.stderr
        published = catalog.current_catalogs(root)["builtin"]
        assert pending.read_bytes() == original_child
        resumed = _cli(root, "--all-registries", "docs", "sync")
        assert resumed["resumed"]
        assert resumed["catalog_digest"] == f"sha256:{published}"
        assert load_json(pending)["repo"]["managed_docs"]["source_locks"]["builtin"] == published


def test_bulk_sync_retains_a_verifiable_legacy_proof_without_rewriting_its_snapshot() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        child = root / "legacy"
        shutil.copytree(FIXTURES_ROOT / "repo_valid", child)
        _cli(child, "feature", "link", ".", "--id", "feat:rfc.9000.connection-migration", "--spec-ids", "spc:0600")
        old = _cli(child, "boundary", "freeze")
        original = Path(old["output_path"]).read_bytes()
        assert "documents" not in json.loads(original)
        _init_workspace(root)
        _cli(root, "workspace", "add", "--path", "legacy")
        assert _cli(root, "--all-registries", "docs", "sync")["passed"]
        assert Path(old["output_path"]).read_bytes() == original
        verified = _cli(root, "--registry", "repo:advanced-example", "release", "verify-local", "--release-id", "rel:1.2.0")
        assert any(pin["document_id"] == "spc:0600" for pin in verified["frozen_documents"]["bnd:2026q2.core"])


def test_workspace_sync_distributes_an_upstream_pack_verified_at_the_root() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        package = _write_pack(root)
        _init_workspace(root)
        shared = _child(root, "identity")
        local = _child(root, "client", local=True)
        upstream = _run_cli_with_package(
            root, "--workspace", str(root), "--registry", "root", "pack", "sync", package, "--all", "--yes",
        )
        assert upstream.returncode == 0, (upstream.stdout, upstream.stderr)
        published = json.loads(upstream.stdout)["catalog_digest"]
        pack = "pack:cli-governance-pack"
        updated = _cli(root, "--all-registries", "docs", "sync", "--source", pack)
        assert updated["catalog_digest"] == published
        for registry_path in (shared, local):
            registry = load_json(registry_path)
            assert registry["repo"]["managed_docs"]["source_locks"][pack] == catalog.digest_key(published)
            assert len([row for row in registry["specs"] if row.get("catalog_source") == pack]) == 1


def test_composed_release_pins_child_proof_and_requires_signed_delivery() -> None:
    ed25519 = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    with workspace_tempdir() as directory:
        root = Path(directory) / "platform"
        shutil.copytree(FIXTURES_ROOT / "repo_valid", root)
        _cli(root, "boundary", "update", ".", "--id", "bnd:2026q2.core", "--status", "draft", "--no-frozen")
        _cli(root, "workspace", "init")
        _cli(root, "--registry", "root", "docs", "sync")
        _child(root, "identity")

        members = [{"registry_id": "repo:identity", "boundary_id": "bnd:default"}]
        save_json(root / "scope.json", {"members": members})
        _cli(root, "--registry", "root", "boundary", "update", "--id", "bnd:2026q2.core", "--members-file", "scope.json")
        blocked = _cli(root, "--registry", "root", "boundary", "freeze", status=1)
        assert "must be frozen" in blocked["error"]
        _cli(root, "--registry", "repo:identity", "boundary", "freeze")
        _cli(root, "--registry", "root", "boundary", "freeze")
        artifact = {"artifact_id": "identity-image", "digest": "sha256:" + "b" * 64}
        save_json(root / "identity-proof.json", {
            "source_revision": "child-build-1", "artifacts": [artifact], "tested_components": [],
        })
        certified = _cli(root, "--registry", "repo:identity", "release", "certify", "--proof-context-file", "identity-proof.json")
        artifact_release = {"registry_id": "repo:identity", "release_id": "rel:0.1.0"}
        component = {**artifact_release, "boundary_id": "bnd:default", "source_revision": "child-build-1",
                     "certification_digest": certified["certification_digest"]}
        requirement = {"phase": "publish", "registry_id": "repo:identity", "artifact_id": "identity-image",
                       "destination": "oci:registry.example/identity", "issuer": "test-ci"}
        save_json(root / "inputs.json", {"components": [component], "delivery_requirements": [requirement]})
        _cli(root, "--registry", "root", "release", "update", "--id", "rel:1.2.0", "--inputs-file", "inputs.json")

        tested = {**artifact_release, "source_revision": "child-build-1", "artifact_digests": [artifact["digest"]]}
        context = {"source_revision": "root-build", "artifacts": [], "tested_components": [tested]}
        save_json(root / "platform-proof.json", context)
        no_evidence = _cli(root, "--registry", "root", "release", "certify", "--proof-context-file", "platform-proof.json", status=1)
        assert "does not record the tested component builds" in no_evidence["error"]
        evidence = load_json(root / ".ssot" / "registry.json")["evidence"][0]
        save_json(root / evidence["path"] / "tested-components.json", {"tested_components": [tested]})
        _cli(root, "--registry", "root", "release", "certify", "--proof-context-file", "platform-proof.json")
        _cli(root, "--registry", "root", "release", "promote")
        _cli(root, "--registry", "root", "release", "publish", status=1)

        key = ed25519.Ed25519PrivateKey.generate()
        save_json(root / ".ssot" / "receipt-issuers.json", {"test-ci": base64.b64encode(key.public_key().public_bytes_raw()).decode()})
        payload = {"schema_version": "1", "phase": "publish",
                   "root_release": {"registry_id": "repo:advanced-example", "release_id": "rel:1.2.0"},
                   "artifact_release": artifact_release, "artifact_id": artifact["artifact_id"], "artifact_digest": artifact["digest"],
                   "destination": requirement["destination"], "issuer": requirement["issuer"],
                   "outcome": "succeeded", "receipt_locator": "test-ci/results/42"}
        receipt = {"payload": payload, "signature": base64.b64encode(key.sign(stable_json_dumps(payload).encode())).decode()}
        save_json(root / "receipts.json", [receipt])
        publication = _cli(root, "--registry", "root", "release", "publish", "--receipts-file", "receipts.json")
        assert load_json(publication["output_path"])["delivery_receipts"] == [receipt]
        _cli(root, "--registry", "repo:identity", "release", "revoke", "--release-id", "rel:0.1.0", "--reason", "Proof withdrawn")
        workspace = _cli(root, "--all-registries", "validate", status=1)
        assert workspace["reference_errors"][0]["code"] == "REVOKED_DEPENDENCY"
