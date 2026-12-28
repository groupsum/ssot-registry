from __future__ import annotations

import base64
import shutil
from pathlib import Path
from typing import Any
from unittest.mock import patch

from ssot_registry.api import workspace_upgrade
from ssot_registry.util.jsonio import load_json, save_json
from ssot_registry.util.registry_lock import write_bytes_atomic

from tests.helpers import FIXTURES_ROOT, workspace_tempdir
from tests.integration.test_cli_workspace import _child, _cli, _init_workspace


def test_workspace_inventory_upgrade_preserves_catalog_bytes() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        manifest = root / ".ssot/workspace.json"
        save_json(manifest, {"schema_version": "1", "root_registry_id": "repo:platform", "registries": {"repo:platform": "."}})
        catalog = next((root / ".ssot/catalog/manifests").glob("*.json"))
        original = catalog.read_bytes()
        assert _cli(root, "workspace", "upgrade", "--dry-run")["changed"]
        assert load_json(manifest)["schema_version"] == "1"
        upgraded = _cli(root, "workspace", "upgrade")
        assert (upgraded["from_schema_version"], upgraded["to_schema_version"]) == ("1", "2")
        assert load_json(manifest)["artifact_formats"] == {"catalog": "1", "proof": "1"}
        assert catalog.read_bytes() == original
        assert not _cli(root, "workspace", "upgrade")["changed"]


def test_scoped_upgrade_refreshes_schemas_only_for_the_selected_registry() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        child = _child(root, "identity")
        root_schema = root / ".ssot/schemas/workspace.schema.json"
        child_schema = child.parent / "schemas/workspace.schema.json"
        root_schema.unlink()
        child_schema.unlink()
        root_upgrade = _cli(root, "--registry", "root", "upgrade")
        assert "workspace.schema.json" in root_upgrade["refreshed_schemas"]
        assert root_schema.is_file()
        assert not child_schema.exists()
        child_upgrade = _cli(root, "--registry", "repo:identity", "upgrade")
        assert "workspace.schema.json" in child_upgrade["refreshed_schemas"]
        assert child_schema.read_bytes() == root_schema.read_bytes()


def test_batch_upgrade_preflights_every_member_and_resumes_with_proofs_intact() -> None:
    with workspace_tempdir() as directory:
        root = Path(directory)
        _init_workspace(root)
        current = _child(root, "identity")
        _cli(root, "--registry", "repo:identity", "boundary", "freeze")
        context = root / "context.json"
        save_json(context, {"source_revision": "source-1", "artifacts": [], "tested_components": []})
        certified = _cli(root, "--registry", "repo:identity", "release", "certify", "--proof-context-file", str(context))
        retired_proof = Path(certified["proof_path"])
        proof_bytes = retired_proof.read_bytes()
        legacy = root / "services" / "legacy"
        shutil.copytree(FIXTURES_ROOT / "repo_v3_upgrade", legacy)
        legacy_path = legacy / ".ssot/registry.json"
        legacy_registry = load_json(legacy_path)
        for boundary in legacy_registry["boundaries"]:
            boundary.update(status="draft", frozen=False)
        save_json(legacy_path, legacy_registry)
        root_path = root / ".ssot/registry.json"
        root_registry = load_json(root_path)
        root_registry["schema_version"] = "0.7.0"
        save_json(root_path, root_registry)
        manifest = root / ".ssot/workspace.json"
        save_json(manifest, {"schema_version": "1", "root_registry_id": "repo:platform", "registries": {
            "repo:platform": ".", "repo:identity": "services/identity", "repo:advanced-example": "services/legacy",
        }})
        preview = workspace_upgrade.upgrade_all_registries(root, dry_run=True)
        assert preview["passed"], {key: value.get("error", value["status"]) for key, value in preview["registries"].items()}
        assert preview["registries"]["repo:advanced-example"]["from_schema_version"] == 3
        assert preview["registries"]["repo:platform"]["status"] == "planned"
        assert preview["registries"]["repo:identity"]["status"] == "current"
        assert load_json(legacy_path)["schema_version"] == 3
        assert load_json(manifest)["schema_version"] == "1"
        previous = load_json(legacy_path)
        save_json(legacy_path, {**previous, "schema_version": "99"})
        blocked = _cli(root, "--all-registries", "upgrade", status=1)
        assert blocked["registries"]["repo:advanced-example"]["status"] == "blocked"
        assert load_json(root_path)["schema_version"] == "0.7.0"
        assert not (root / ".ssot/upgrade-pending.json").exists()
        save_json(legacy_path, previous)

        commit = workspace_upgrade._commit_member

        def interrupt(directory: Path, plan: dict[str, Any]) -> None:
            if directory == legacy:
                name, item = next(
                    (name, item) for name, item in plan.items()
                    if name != ".ssot/registry.json" and item["payload"] is not None
                )
                write_bytes_atomic(directory / name, base64.b64decode(item["payload"]))
                raise OSError("interrupted partway through child commit")
            commit(directory, plan)

        with patch.object(workspace_upgrade, "_commit_member", side_effect=interrupt):
            stopped = workspace_upgrade.upgrade_all_registries(root)
        assert not stopped["passed"]
        assert load_json(root_path)["schema_version"] == "0.8.0"
        assert load_json(legacy_path)["schema_version"] == 3
        resumed = _cli(root, "--all-registries", "upgrade", "--write-report")
        assert resumed["resumed"] and Path(resumed["report_path"]).is_file()
        assert load_json(legacy_path)["schema_version"] == "0.8.0"
        assert load_json(manifest)["schema_version"] == "2"
        assert (legacy / ".ssot/schemas/workspace.proof.schema.json").is_file()
        assert load_json(current)["releases"][0]["workspace_certification_digest"] == certified["certification_digest"].split(":")[1]
        assert retired_proof.read_bytes() == proof_bytes
        assert _cli(root, "--registry", "repo:identity", "release", "verify-local")["passed"]
        assert _cli(root, "--all-registries", "validate")["passed"]
        assert _cli(root, "--all-registries", "upgrade")["registries"]["repo:platform"]["status"] == "current"
