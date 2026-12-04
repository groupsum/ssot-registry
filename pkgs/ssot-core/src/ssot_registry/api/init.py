from __future__ import annotations

from pathlib import Path

from ssot_contracts.schema import list_schema_names, load_schema_text
from ssot_registry.api.documents import sync_all_documents
from ssot_registry.model.registry import build_minimal_registry, default_paths
from ssot_registry.util.errors import RegistryError
from ssot_registry.util.registry_lock import write_bytes_atomic
from .config import ensure_repo_config
from .save import save_registry_unchecked
from .validate import validate_registry, validate_registry_document


def refresh_schema_tree(destination: Path) -> list[str]:
    changed = []
    for name in list_schema_names():
        target = destination / name
        contents = load_schema_text(name).encode("utf-8")
        if not target.is_file() or target.read_bytes() != contents:
            write_bytes_atomic(target, contents)
            changed.append(name)
    return changed


def initialize_repo(
    path: str | Path,
    repo_id: str,
    repo_name: str,
    version: str,
    force: bool = False,
    *,
    docs_mode: str | None = None,
) -> dict[str, object]:
    from . import document_catalog as catalog
    from .workspace import find_workspace, load_workspace

    repo_root = Path(path).resolve()
    workspace_path = find_workspace(repo_root)
    workspace = load_workspace(workspace_path) if workspace_path is not None and workspace_path != repo_root else None
    mode = (docs_mode or "shared") if workspace is not None else None
    if docs_mode == "shared" and workspace is None:
        raise RegistryError("Shared document mode requires a child of an initialized workspace")

    paths = default_paths()
    registry_path = repo_root / paths["ssot_root"] / "registry.json"
    if registry_path.exists() and (not force or workspace_path is not None):
        raise RegistryError(f"Registry already exists: {registry_path}")

    registry = build_minimal_registry(repo_id, repo_name, version)
    if workspace is not None:
        digest = catalog.current_catalogs(workspace.root).get("builtin")
        if digest is None:
            raise RegistryError("No built-in workspace catalog; run --registry root docs sync first")
        manifest = catalog.read_catalog(workspace.root, digest, "builtin")
        blobs = catalog.catalog_blobs(workspace.root, manifest)
        registry = catalog.registry_with_catalog(registry, manifest, workspace.root_id, mode=mode)
        report = validate_registry_document(registry, registry_path, repo_root, staged_catalog=(manifest, blobs))
        if not report["passed"]:
            raise RegistryError(f"New registry would not validate: {report['failures']}")
        if mode == "local":
            catalog.save_catalog(repo_root, manifest, blobs)

    for key, relative_path in paths.items():
        (repo_root / relative_path).mkdir(parents=True, exist_ok=True)

    save_registry_unchecked(registry_path, registry)

    refresh_schema_tree(repo_root / paths["schema_root"])
    config_result = ensure_repo_config(repo_root)
    if workspace is None:
        sync_all_documents(registry_path)

    report = validate_registry(registry_path)
    if not report["passed"]:
        raise RegistryError("Newly initialized registry did not validate")

    return {
        "passed": True,
        "registry_path": registry_path.as_posix(),
        "repo_root": repo_root.as_posix(),
        "config_path": config_result["config_path"],
        "docs_mode": mode or "local",
        **({"catalog_digest": f"sha256:{digest}", "documents_bound": sum(len(rows) for rows in manifest["documents"].values()),
            "objects_copied": len(blobs) if mode == "local" else 0} if workspace is not None else {}),
    }
