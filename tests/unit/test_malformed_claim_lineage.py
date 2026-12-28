from __future__ import annotations

import json
import unittest
from pathlib import Path

from ssot_contracts.values import record, strings
from ssot_registry.api import validate_registry
from ssot_registry.api.status_sync import sync_automated_statuses
from ssot_registry.guards.claim_closure import (
    _dependency_closure_contains as closure_contains,
)
from ssot_registry.guards.feature_claims import (
    _dependency_closure_contains as ceiling_contains,
)
from ssot_registry.util.jsonio import save_json

from tests.helpers import run_cli, temp_repo_from_fixture


class MalformedClaimLineageTests(unittest.TestCase):
    def test_invalid_dependency_members_keep_validation_diagnostics(self) -> None:
        for dependencies, has_lineage in (
            ([123], False),
            ([123, "clm:low"], True),
            ([{"id": "clm:low"}], False),
            ([{"id": "clm:low"}, "clm:low"], True),
        ):
            with self.subTest(dependencies=dependencies), temp_repo_from_fixture("repo_valid") as tmp:
                repo = Path(tmp) / "repo"
                path = repo / ".ssot" / "registry.json"
                registry = json.loads(path.read_text(encoding="utf-8"))
                claim = registry["claims"][0]
                feature = registry["features"][0]
                lower = dict(claim, id="clm:low", tier="T0", status="declared", test_ids=[], evidence_ids=[])
                registry["claims"].append(lower)
                feature["claim_ids"].append(lower["id"])
                claim["depends_on_claim_ids"] = dependencies
                save_json(path, registry)
                original = path.read_bytes()

                report = validate_registry(repo)
                failures = report["failures"]
                self.assertFalse(report["passed"])
                self.assertIn(
                    f"claims.{claim['id']}.depends_on_claim_ids must be a list of strings",
                    failures,
                )
                ceiling_failure = (
                    f"features.{feature['id']} is capped below implemented by claim clm:low"
                    " outside satisfying claim lineage"
                )
                self.assertEqual(ceiling_failure in failures, not has_lineage, failures)

                cli = run_cli("validate", str(repo))
                self.assertEqual(cli.returncode, 1, cli.stderr)
                self.assertNotIn("Traceback", cli.stderr)
                self.assertEqual(json.loads(cli.stdout)["failures"], failures)
                self.assertFalse(json.loads(cli.stdout)["passed"])

                sync = sync_automated_statuses(repo, dry_run=True)
                self.assertFalse(sync["passed"])
                self.assertTrue(
                    any("depends_on_claim_ids" in failure for failure in strings(record(sync["validation"])["failures"]))
                )
                self.assertEqual(path.read_bytes(), original)

    def test_transitive_dependency_walks_and_cycles(self) -> None:
        claims: dict[str, dict[str, object]] = {
            "clm:high": {"depends_on_claim_ids": ["clm:mid"]},
            "clm:mid": {"depends_on_claim_ids": ["clm:low"]},
            "clm:low": {"depends_on_claim_ids": []},
        }
        index = {"claims": claims}
        for walker in (closure_contains, ceiling_contains):
            with self.subTest(walker=walker.__module__):
                self.assertTrue(walker(claims["clm:high"], "clm:low", index))
                claims["clm:mid"]["depends_on_claim_ids"] = ["clm:high"]
                self.assertFalse(walker(claims["clm:high"], "clm:low", index))
                claims["clm:mid"]["depends_on_claim_ids"] = ["clm:low"]


if __name__ == "__main__":
    unittest.main()
