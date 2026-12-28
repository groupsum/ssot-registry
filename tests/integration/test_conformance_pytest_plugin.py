from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import temp_repo_from_fixture

REPO_ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(importlib.util.find_spec("pytest") is not None, "pytest is not installed")
class ConformancePytestPluginTests(unittest.TestCase):
    def test_plugin_writes_machine_readable_evidence(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        evidence_path = repo / ".ssot" / "evidence" / "conformance" / "plugin-evidence.json"
        custom_test = repo / "license.example"
        custom_test.touch()
        (repo / "conftest.py").write_text(
            """import pytest

class LicenseItem(pytest.Item):
    def runtest(self):
        pass

class LicenseFile(pytest.File):
    def collect(self):
        yield LicenseItem.from_parent(self, name="license-audit")

def pytest_collect_file(file_path, parent):
    if file_path.suffix == ".example":
        return LicenseFile.from_parent(parent, path=file_path)
""",
            encoding="utf-8",
        )

        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [
                str(REPO_ROOT / "pkgs" / "030-core" / "ssot-core" / "src"),
                str(REPO_ROOT / "pkgs" / "020-codegen" / "ssot-codegen" / "src"),
                str(REPO_ROOT / "pkgs" / "035-views" / "ssot-views" / "src"),
                str(REPO_ROOT / "pkgs" / "000-contracts" / "ssot-contracts" / "src"),
                str(REPO_ROOT / "pkgs" / "050-cli" / "ssot-cli" / "src"),
                str(REPO_ROOT / "pkgs" / "060-integrations" / "ssot-tui" / "src"),
                str(REPO_ROOT / "pkgs" / "040-conformance" / "ssot-conformance" / "src"),
            ]
        )
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                str(REPO_ROOT / "pkgs" / "040-conformance" / "ssot-conformance" / "src" / "ssot_conformance" / "cases" / "test_registry_contract.py"),
                str(custom_test),
                "-p",
                "ssot_conformance.plugin",
                f"--ssot-repo-root={repo}",
                "--ssot-conformance-profile=registry",
                f"--ssot-conformance-evidence-output={evidence_path}",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["profiles"], ["registry"])
        self.assertEqual(payload["summary"]["total"], 2)
        custom_case = next(case for case in payload["cases"] if case["nodeid"].endswith("::license-audit"))
        self.assertIsNone(custom_case["family"])
        self.assertEqual(custom_case["outcome"], "passed")


if __name__ == "__main__":
    unittest.main()
