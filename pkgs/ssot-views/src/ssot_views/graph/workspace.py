from __future__ import annotations

import json
from typing import Any

from .export_json import build_graph_json


def build_workspace_graph(registries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    nodes = []
    edges = []
    catalog_nodes = set()
    for member, registry in registries.items():
        local = build_graph_json(registry)
        nodes.extend({**node, "id": f"{member}/{node['id']}", "registry_id": member} for node in local["nodes"])
        edges.extend({
            **edge, "from": f"{member}/{edge['from']}", "to": f"{member}/{edge['to']}",
        } for edge in local["edges"])
        for section, field, target_id, relation in (
            ("boundaries", "workspace_members", "boundary_id", "COMPOSES_BOUNDARY"),
            ("releases", "workspace_components", "release_id", "PINS_RELEASE"),
        ):
            for row in registry[section]:
                for ref in row.get(field, []):
                    edges.append({
                        "from": f"{member}/{row['id']}", "to": f"{ref['registry_id']}/{ref[target_id]}", "type": relation,
                    })
        state = registry["repo"].get("managed_docs") or {}
        for source, digest in sorted(state.get("source_locks", {}).items()):
            catalog_node = f"{state['catalog_registry_id']}/catalog:{source}@{digest}"
            if catalog_node not in catalog_nodes:
                nodes.append({
                    "id": catalog_node, "kind": "catalog", "title": source, "registry_id": state["catalog_registry_id"],
                })
                catalog_nodes.add(catalog_node)
            for section in ("adrs", "specs"):
                for row in registry[section]:
                    if row.get("catalog_source") == source:
                        edges.append({"from": f"{member}/{row['id']}", "to": catalog_node, "type": "LOCKED_TO"})
    return {"nodes": nodes, "edges": edges}


def render_workspace_dot(graph: dict[str, Any]) -> str:
    lines = ["digraph workspace {"]
    lines.extend(f"  {json.dumps(node['id'])} [label={json.dumps(node.get('title', node['id']))}];" for node in graph["nodes"])
    lines.extend(f"  {json.dumps(edge['from'])} -> {json.dumps(edge['to'])} [label={json.dumps(edge['type'])}];" for edge in graph["edges"])
    return "\n".join([*lines, "}", ""])
