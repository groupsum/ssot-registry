from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = PROJECT_ROOT / "tests" / "fixtures"
CORE_SRC_ROOT = PROJECT_ROOT / "pkgs" / "030-core" / "ssot-core" / "src"
CONTRACTS_SRC_ROOT = PROJECT_ROOT / "pkgs" / "000-contracts" / "ssot-contracts" / "src"
VIEWS_SRC_ROOT = PROJECT_ROOT / "pkgs" / "010-views" / "ssot-views" / "src"
CODEGEN_SRC_ROOT = PROJECT_ROOT / "pkgs" / "020-codegen" / "ssot-codegen" / "src"
CLI_SRC_ROOT = PROJECT_ROOT / "pkgs" / "050-cli" / "ssot-cli" / "src"
MCP_SRC_ROOT = PROJECT_ROOT / "pkgs" / "060-integrations" / "ssot-mcp" / "src"
TUI_SRC_ROOT = PROJECT_ROOT / "pkgs" / "060-integrations" / "ssot-tui" / "src"
CONFORMANCE_SRC_ROOT = PROJECT_ROOT / "pkgs" / "040-conformance" / "ssot-conformance" / "src"
PACK_CONTRACTS_SRC_ROOT = PROJECT_ROOT / "pkgs" / "000-contracts" / "ssot-pack-contracts" / "src"
TEMP_ROOT = PROJECT_ROOT / ".tmp_test_runs"


def workspace_tempdir() -> tempfile.TemporaryDirectory[str]:
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=TEMP_ROOT)


def temp_repo_from_fixture(name: str) -> tempfile.TemporaryDirectory[str]:
    temp_dir = workspace_tempdir()
    target = Path(temp_dir.name) / "repo"
    shutil.copytree(FIXTURES_ROOT / name, target)
    return temp_dir


def run_cli(*args: str, cwd: str | Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    pythonpath_parts = [
        str(CORE_SRC_ROOT),
        str(CODEGEN_SRC_ROOT),
        str(VIEWS_SRC_ROOT),
        str(CONTRACTS_SRC_ROOT),
        str(CLI_SRC_ROOT),
        str(MCP_SRC_ROOT),
        str(TUI_SRC_ROOT),
        str(CONFORMANCE_SRC_ROOT),
        str(PACK_CONTRACTS_SRC_ROOT),
    ]
    existing = env.get("PYTHONPATH")
    if existing:
        pythonpath_parts.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)
    return subprocess.run(
        [sys.executable, "-m", "ssot_registry", *args],
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
