from __future__ import annotations

from pathlib import Path
from typing import Any

from ssot_contracts.values import record

from ssot_registry.graph.workspace import build_workspace_graph, render_workspace_dot
from ssot_registry.util.errors import RegistryError, ValidationError
from ssot_registry.util.jsonio import save_json

from .validate import validate_registry
from .workspace import load_workspace


def _managed_revisions(registries: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    summaries = {}
    for registry_id, registry in registries.items():
        state = registry["repo"].get("managed_docs") or {}
        for source, digest in state.get("source_locks", {}).items():
            summary = summaries.setdefault((source, digest), {
                "source": source, "digest": digest, "consumers": [], "stores": [],
            })
            summary["consumers"].append(registry_id)
            store = registry_id if state["mode"] == "local" else state["catalog_registry_id"]
            if store not in summary["stores"]:
                summary["stores"].append(store)
    return [summaries[key] for key in sorted(summaries)]


def validate_workspace(path: str | Path | None = None, *, write_report: bool = False) -> dict[str, Any]:
    workspace = load_workspace(path)
    reports = {}
    registries = {}
    for member in workspace.ordered_ids():
        try:
            registry_path, registry = workspace.registry(member)
            reports[member] = validate_registry(registry_path)
            if reports[member]["passed"]:
                registries[member] = registry
        except (RegistryError, OSError, ValueError) as exc:
            reports[member] = {"passed": False, "failures": [str(exc)]}
    errors = []
    for member, registry in registries.items():
        for section, field, target_section, id_key in (
            ("boundaries", "workspace_members", "boundaries", "boundary_id"),
            ("releases", "workspace_components", "releases", "release_id"),
        ):
            for row in registry.get(section, []):
                for ref in row.get(field, []):
                    target = registries.get(ref["registry_id"], {})
                    entity = next((item for item in target.get(target_section, []) if item["id"] == ref[id_key]), None)
                    if entity is None or (target_section == "releases" and entity.get("status") == "revoked"):
                        errors.append({"registry_id": member, "entity_id": row["id"], "target": ref,
                                       "code": "UNRESOLVED_REFERENCE" if entity is None else "REVOKED_DEPENDENCY"})
    result = {
        "passed": not errors and all(report["passed"] for report in reports.values()),
        "root_registry_id": workspace.root_id,
        "registries": reports,
        "reference_errors": errors,
        "managed_catalogs": _managed_revisions(registries),
    }
    if write_report:
        output = workspace.root / ".ssot" / "reports" / "workspace" / "validation.report.json"
        result["report_path"] = output.as_posix()
        save_json(output, result)
    return result


def export_workspace(path: str | Path | None, output_format: str, output: str | None, *, graph: bool = False) -> dict[str, Any]:
    workspace = load_workspace(path)
    if output_format not in ({"json", "dot"} if graph else {"json"}):
        raise ValidationError("Workspace export supports JSON and, for graphs, DOT")
    validation = validate_workspace(workspace.root)
    if not validation["passed"]:
        return validation
    bundle = {
        member: {"path": workspace.members[member], "registry": workspace.registry(member)[1]}
        for member in workspace.ordered_ids()
    }
    artifact = {"schema_version": "1", "root_registry_id": workspace.root_id}
    if graph:
        artifact.update(build_workspace_graph({member: record(entry["registry"]) for member, entry in bundle.items()}))
        default = workspace.root / ".ssot" / "graphs" / f"workspace.graph.{output_format}"
    else:
        artifact["registries"] = bundle
        default = workspace.root / ".ssot" / "exports" / "workspace.registries.json"
    destination = Path(output) if output else default
    if output_format == "dot":
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_workspace_dot(artifact), encoding="utf-8")
    else:
        save_json(destination, artifact)
    return {"passed": True, "format": output_format, "output_path": destination.as_posix()}
