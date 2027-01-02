from __future__ import annotations

import json
import unittest
from pathlib import Path

from ssot_registry.api.lifecycle import set_feature_lifecycle
from ssot_registry.api.validate import validate_registry
from ssot_registry.util.errors import GuardError
from ssot_registry.util.jsonio import save_json

from tests.helpers import run_cli, temp_repo_from_fixture


class MalformedBoundaryMemberTests(unittest.TestCase):
    def test_api_and_cli_preserve_boundary_diagnostics(self) -> None:
        for field in ("feature_ids", "profile_ids"):
            for without_releases in (False, True):
                with self.subTest(field=field, without_releases=without_releases):
                    temp_dir = temp_repo_from_fixture("repo_valid")
                    self.addCleanup(temp_dir.cleanup)
                    repo = Path(temp_dir.name) / "repo"
                    path = repo / ".ssot" / "registry.json"
                    registry = json.loads(path.read_text(encoding="utf-8"))
                    registry["boundaries"][0][field] = [123]
                    if without_releases:
                        registry["releases"] = []
                    save_json(path, registry)
                    original = path.read_bytes()

                    report = validate_registry(repo)
                    result = run_cli("validate", str(repo))
                    self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
                    cli_report = json.loads(result.stdout)
                    prefix = f"boundaries.bnd:2026q2.core.{field}"
                    for payload in (report, cli_report):
                        self.assertFalse(payload["passed"])
                        self.assertIn(f"{prefix} must be a list of strings", payload["failures"])
                        self.assertIn(f"{prefix} contains a non-normalized id 123", payload["failures"])
                        if without_releases:
                            self.assertIn(
                                "program.active_release_id references missing release rel:1.2.0",
                                payload["failures"],
                            )
                    self.assertEqual(path.read_bytes(), original)

    def test_malformed_scope_rejects_lifecycle_transition_without_writing(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        feature_id = registry["features"][0]["id"]
        boundary = registry["boundaries"][0]
        for field, value in (
            ("feature_ids", [123, feature_id]),
            ("feature_ids", feature_id),
            ("profile_ids", [None]),
            ("profile_ids", "prf:invalid"),
        ):
            with self.subTest(field=field, value=value):
                boundary.update(feature_ids=[], profile_ids=[])
                boundary[field] = value
                save_json(path, registry)
                original = path.read_bytes()
                with self.assertRaisesRegex(GuardError, f"{field} must be a list of strings"):
                    set_feature_lifecycle(repo, [feature_id], "obsolete", note="Retired")
                self.assertEqual(path.read_bytes(), original)
