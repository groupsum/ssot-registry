from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


class ReleaseWorkflowTests(unittest.TestCase):
    def test_root_pyproject_is_workspace_only(self) -> None:
        data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("tool", data)
        self.assertIn("uv", data["tool"])
        self.assertNotIn("project", data)

    def test_governed_workflows_use_the_catalog_pin(self) -> None:
        profile = tomllib.loads(_read(".github/monorepo.toml"))
        revision = profile["actions_ref"]
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        for caller, target in {
            "ci": "monorepo-ci",
            "release": "monorepo-release",
            "release-prepare": "monorepo-release-prepare",
            "ssot-governance": "ssot-governance",
        }.items():
            workflow = _read(f".github/workflows/{caller}.yml")
            self.assertIn(f"cobycloud/actions/.github/workflows/reusable-{target}.yml@{revision}", workflow)
            self.assertIn(f'actions-revision: "{revision}"', workflow)
            self.assertNotIn("steps:", workflow)

    def test_publish_requires_explicit_dispatch_and_protected_environment(self) -> None:
        release = _read(".github/workflows/release.yml")
        self.assertIn("workflow_dispatch:", release)
        self.assertIn("default: false", release)
        self.assertIn("id-token: write", release)
        for key in ("release-id", "publish-pypi", "publisher-environment"):
            self.assertIn(key + ": " + "${{ inputs." + key.replace("-", "_") + " }}", release)
        self.assertFalse(list((REPO_ROOT / ".github/workflows").glob("publish-ssot-*.yml")))

    def test_compatibility_supplements_shared_python_312(self) -> None:
        workflow = _read(".github/workflows/python-compatibility.yml")
        self.assertIn('python: ["3.11", "3.13", "3.14", "3.15"]', workflow)
        self.assertIn("uv sync --locked --all-packages", workflow)
        self.assertIn("pytest --import-mode=importlib", workflow)

    def test_sync_packaged_docs_uses_contract_package_templates(self) -> None:
        script = _read("scripts/sync_packaged_docs.py")
        self.assertIn("pkgs", script)
        self.assertIn("ssot_contracts", script)
        self.assertIn("ssot_registry", script)
        self.assertIn("validate_number_ranges", script)


if __name__ == "__main__":
    unittest.main()
