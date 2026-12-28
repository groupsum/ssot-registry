from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ssot_contracts.values import record
from ssot_mcp.server import build_server
from ssot_mcp.tools import MCP_CLI_ROOT_TOOL_NAME, get_ssot_cli_surface

from scripts.generate_cli_surface_manifest import generate_manifest
from tests.helpers import temp_repo_from_fixture


def build_surface_and_server() -> tuple[dict[str, Any], Any]:
    return get_ssot_cli_surface(), build_server()


def server_tool_names(server: Any) -> set[str]:  # noqa: ANN401 - Dynamic MCP tool interface.
    return {tool.name for tool in server._tool_manager.list_tools()}


def tool_for_path(server: Any, surface: dict[str, object], path: str) -> Any:  # noqa: ANN401 - Dynamic MCP tool interface.
    tool_name = record(surface["tool_name_by_path"])[path]
    return server._tool_manager.get_tool(tool_name)


def live_manifest() -> dict[str, object]:
    return generate_manifest()


def temp_repo_path() -> tuple[TemporaryDirectory[str], Path]:
    temp_dir = temp_repo_from_fixture("repo_valid")
    return temp_dir, Path(temp_dir.name) / "repo"


__all__ = [
    "MCP_CLI_ROOT_TOOL_NAME",
    "build_surface_and_server",
    "live_manifest",
    "server_tool_names",
    "temp_repo_path",
    "tool_for_path",
]
