from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ssot_contracts.values import record, string
from ssot_registry.api.document_catalog import catalog_state, current_catalogs
from ssot_registry.api.document_proof import verify_frozen_documents
from ssot_registry.api.validate import validate_registry
from ssot_registry.api.workspace import (
    edit_workspace,
    initialize_workspace,
    load_workspace,
    workspace_entry,
)
from ssot_registry.api.workspace_sync import set_document_mode, sync_documents


def register_workspace(subparsers: Any) -> None:  # noqa: ANN401 - Dynamic CLI dispatch.
    workspace = subparsers.add_parser("workspace", help="Manage the workspace registry inventory.")
    commands = workspace.add_subparsers(dest="workspace_command", required=True)
    for name in ("init", "list", "show", "add", "move", "remove", "upgrade"):
        command = commands.add_parser(name)
        if name in {"show", "move", "remove"}:
            command.add_argument("--id", required=True)
        if name in {"add", "move"}:
            command.add_argument("--path", required=True, dest="member_path")
        if name == "upgrade":
            command.add_argument("--dry-run", action="store_true")
        command.set_defaults(func=run_workspace)


def register_docs(subparsers: Any) -> None:  # noqa: ANN401 - Dynamic CLI dispatch.
    docs = subparsers.add_parser("docs", help="Manage pinned workspace ADR and SPEC catalogs.")
    commands = docs.add_subparsers(dest="docs_command", required=True)
    commands.add_parser("status").set_defaults(func=run_docs)
    sync = commands.add_parser("sync")
    sync.add_argument("--source", default="builtin")
    sync.add_argument("--catalog-digest")
    sync.add_argument("--dry-run", action="store_true")
    sync.set_defaults(func=run_docs)
    mode = commands.add_parser("set-mode")
    mode.add_argument("--mode", choices=["shared", "local"], required=True)
    mode.add_argument("--apply", action="store_true")
    mode.set_defaults(func=run_docs)


def run_workspace(args: argparse.Namespace) -> Any:  # noqa: ANN401 - Forward the wrapped callable signature.
    action = args.workspace_command
    if action == "init":
        return initialize_workspace(args.workspace or ".")
    if action == "upgrade":
        from ssot_registry.api.workspace_upgrade import upgrade_workspace_format

        return upgrade_workspace_format(args.workspace, dry_run=args.dry_run)
    if action in {"add", "move", "remove"}:
        return edit_workspace(args.workspace, action, registry_id=getattr(args, "id", None), relative=getattr(args, "member_path", None))
    workspace = load_workspace(args.workspace)
    if action == "show":
        return workspace_entry(workspace, args.id)
    return {
        "passed": True, "schema_version": workspace.schema_version,
        "registries": [workspace_entry(workspace, member) for member in workspace.ordered_ids()],
    }


def run_docs(args: argparse.Namespace) -> dict[str, Any]:
    workspace = load_workspace(args.workspace)
    if args.all_registries:
        return sync_documents(workspace.root, all_registries=True, source=args.source, dry_run=args.dry_run)
    registry_id = args.registry
    if registry_id is None:
        from ssot_registry.api.load import load_registry

        _, _, registry = load_registry(workspace.root if args.workspace else Path.cwd())
        registry_id = string(record(registry["repo"])["id"])
    if args.docs_command == "sync":
        return sync_documents(workspace.root, registry_id=registry_id, source=args.source, catalog_digest=args.catalog_digest,
                              dry_run=args.dry_run)
    if args.docs_command == "set-mode":
        return set_document_mode(workspace.root, registry_id, args.mode, apply=args.apply)
    path, registry = workspace.registry(registry_id)
    report = validate_registry(path)
    retained = verify_frozen_documents(path.parent.parent, registry) if report["passed"] else []
    return {
        "passed": report["passed"], "registry_id": registry["repo"]["id"], "managed_docs": catalog_state(registry),
        "failures": report["failures"], "retained_frozen_documents": retained,
        **({"catalogs": current_catalogs(workspace.root)} if registry["repo"]["id"] == workspace.root_id else {}),
    }
