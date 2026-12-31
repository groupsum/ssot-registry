from __future__ import annotations

import json
import unittest
from pathlib import Path

from ssot_registry.util.jsonio import save_json

from tests.helpers import run_cli, temp_repo_from_fixture


class CliClaimSurfaceTests(unittest.TestCase):
    def test_claim_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        create = run_cli(
            "claim",
            "create",
            str(repo),
            "--id",
            "clm:cli.generated.t1",
            "--title",
            "CLI generated claim",
            "--status",
            "asserted",
            "--tier",
            "T3",
            "--kind",
            "conformance",
            "--description",
            "generated claim",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
            "--test-ids",
            "tst:pytest.rfc.9000.connection-migration",
            "--evidence-ids",
            "evd:t3.rfc.9000.connection-migration.bundle",
        )
        self.assertEqual(create.returncode, 0, create.stderr)

        get_result = run_cli("claim", "get", str(repo), "--id", "clm:cli.generated.t1")
        self.assertEqual(get_result.returncode, 0, get_result.stderr)
        self.assertEqual(json.loads(get_result.stdout)["tier"], "T3")

        list_result = run_cli("claim", "list", str(repo))
        self.assertEqual(list_result.returncode, 0, list_result.stderr)
        list_payload = json.loads(list_result.stdout)
        self.assertIsInstance(list_payload, list)
        ids = {row["id"] for row in list_payload}
        self.assertIn("clm:cli.generated.t1", ids)

        update = run_cli(
            "claim",
            "update",
            str(repo),
            "--id",
            "clm:cli.generated.t1",
            "--description",
            "updated generated claim",
        )
        self.assertEqual(update.returncode, 0, update.stderr)

        set_status = run_cli("claim", "set-status", str(repo), "--id", "clm:cli.generated.t1", "--status", "evidenced")
        self.assertEqual(set_status.returncode, 0, set_status.stderr)

        set_tier = run_cli("claim", "set-tier", str(repo), "--id", "clm:cli.generated.t1", "--tier", "T3")
        self.assertEqual(set_tier.returncode, 0, set_tier.stderr)
        self.assertFalse(json.loads(set_tier.stdout)["changed"])

        mutate_tier = run_cli("claim", "set-tier", str(repo), "--id", "clm:cli.generated.t1", "--tier", "T4")
        self.assertNotEqual(mutate_tier.returncode, 0)
        self.assertIn("tier is immutable", mutate_tier.stdout)

        lower_claim = run_cli(
            "claim",
            "create",
            str(repo),
            "--id",
            "clm:cli.generated.lower.t1",
            "--title",
            "CLI lower claim",
            "--tier",
            "T1",
            "--kind",
            "conformance",
            "--description",
            "lower-tier claim",
        )
        self.assertEqual(lower_claim.returncode, 0, lower_claim.stderr)

        higher_claim = run_cli(
            "claim",
            "create",
            str(repo),
            "--id",
            "clm:cli.generated.higher.t2",
            "--title",
            "CLI higher claim",
            "--tier",
            "T2",
            "--kind",
            "conformance",
            "--description",
            "higher-tier claim",
            "--depends-on-claim-ids",
            "clm:cli.generated.lower.t1",
        )
        self.assertEqual(higher_claim.returncode, 0, higher_claim.stderr)
        higher_payload = json.loads(higher_claim.stdout)["entity"]
        self.assertEqual(higher_payload["depends_on_claim_ids"], ["clm:cli.generated.lower.t1"])

        invalid_lineage = run_cli(
            "claim",
            "create",
            str(repo),
            "--id",
            "clm:cli.generated.invalid.t1",
            "--title",
            "CLI invalid lineage claim",
            "--tier",
            "T1",
            "--kind",
            "conformance",
            "--description",
            "invalid claim lineage",
            "--depends-on-claim-ids",
            "clm:cli.generated.higher.t2",
        )
        self.assertNotEqual(invalid_lineage.returncode, 0)
        self.assertIn("dependencies must be lower than T1", invalid_lineage.stdout)

        evaluate = run_cli("claim", "evaluate", str(repo), "--claim-id", "clm:cli.generated.t1")
        self.assertEqual(evaluate.returncode, 0, evaluate.stderr)
        self.assertTrue(json.loads(evaluate.stdout)["passed"])

        evaluate_gate = run_cli("claim", "evaluate", str(repo), "--claim-id", "clm:cli.generated.t1", "--include-tier-gate")
        self.assertEqual(evaluate_gate.returncode, 0, evaluate_gate.stderr)
        gate_payload = json.loads(evaluate_gate.stdout)
        self.assertTrue(gate_payload["passed"])
        self.assertEqual(gate_payload["claims"][0]["tier_gate"]["requested_tier"], "T3")
        self.assertEqual(gate_payload["claims"][0]["tier_gate"]["approved_tier"], "T3")

        unlink = run_cli("claim", "unlink", str(repo), "--id", "clm:cli.generated.t1", "--feature-ids", "feat:rfc.9000.connection-migration")
        self.assertEqual(unlink.returncode, 0, unlink.stderr)

        relink = run_cli("claim", "link", str(repo), "--id", "clm:cli.generated.t1", "--feature-ids", "feat:rfc.9000.connection-migration")
        self.assertEqual(relink.returncode, 0, relink.stderr)

        delete = run_cli("claim", "delete", str(repo), "--id", "clm:cli.generated.t1")
        self.assertEqual(delete.returncode, 0, delete.stderr)
        self.assertTrue(json.loads(delete.stdout)["passed"])


    def test_evaluate_reports_malformed_feature_links(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        claim = registry["claims"][0]
        claim_id = claim["id"]
        valid_links = list(claim["feature_ids"])
        # A second claim shows that one malformed claim does not hide the others.
        control_id = "clm:control.t3"
        registry["claims"].append({**claim, "id": control_id})
        for evidence in registry["evidence"]:
            evidence["claim_ids"].append(control_id)

        for feature_ids, bad_link in (([123], "123"), ([*valid_links, 123], "123"), ([["nested"]], "['nested']"), (None, "None")):
            claim["feature_ids"] = feature_ids
            save_json(path, registry)
            for flags in ([], ["--include-tier-gate"]):
                with self.subTest(feature_ids=feature_ids, flags=flags):
                    result = run_cli("claim", "evaluate", str(repo), *flags)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    payload = json.loads(result.stdout)
                    self.assertFalse(payload["passed"])
                    reports = {report["claim_id"]: report for report in payload["claims"]}
                    self.assertFalse(reports[claim_id]["passed"])
                    self.assertFalse(reports[claim_id]["checks"]["implemented_features"])
                    self.assertEqual(
                        reports[claim_id]["failures"],
                        [
                            f"Claim {claim_id} has a malformed feature link {bad_link}; expected a feature ID string",
                            f"Claim {claim_id} requires implemented linked features",
                        ],
                    )
                    self.assertTrue(set(reports[claim_id]["failures"]) <= set(payload["failures"]))
                    self.assertTrue(reports[control_id]["passed"], reports[control_id]["failures"])

        claim["feature_ids"] = valid_links
        save_json(path, registry)
        control = run_cli("claim", "evaluate", str(repo))
        self.assertEqual(control.returncode, 0, control.stderr or control.stdout)
        self.assertTrue(json.loads(control.stdout)["passed"])

    def test_malformed_feature_link_does_not_hide_a_real_feature_failure(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        feature = registry["features"][0]
        feature["plan"]["target_claim_tier"] = "T4"
        registry["claims"][0]["feature_ids"].append(123)
        save_json(path, registry)

        result = run_cli("claim", "evaluate", str(repo))
        self.assertEqual(result.returncode, 1, result.stderr)
        failures = json.loads(result.stdout)["claims"][0]["failures"]
        self.assertTrue(any("malformed feature link 123" in failure for failure in failures), failures)
        self.assertTrue(any(f"below feature target tier T4 on {feature['id']}" in failure for failure in failures), failures)

    def test_tier_gate_default_policy_accepts_null(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))

        baseline = run_cli("claim", "evaluate", str(repo), "--include-tier-gate")
        self.assertEqual(baseline.returncode, 0, baseline.stderr or baseline.stdout)
        expected = json.loads(baseline.stdout)
        self.assertTrue(expected["passed"])
        self.assertTrue(expected["claims"])
        self.assertTrue(expected["claims"][0]["tier_gate"]["checks"]["t3_gate"])

        without_gate = run_cli("claim", "evaluate", str(repo))
        self.assertEqual(without_gate.returncode, 0, without_gate.stderr)

        for policy in (None, {}):
            with self.subTest(policy=policy):
                registry["guard_policies"]["claim_tier_gates"] = policy
                save_json(path, registry)
                validate = run_cli("validate", str(repo))
                self.assertEqual(validate.returncode, 0, validate.stderr or validate.stdout)
                self.assertTrue(json.loads(validate.stdout)["passed"])
                result = run_cli("claim", "evaluate", str(repo), "--include-tier-gate")
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                self.assertEqual(json.loads(result.stdout), expected)
                plain = run_cli("claim", "evaluate", str(repo))
                self.assertEqual(plain.returncode, 0, plain.stderr)
                self.assertEqual(json.loads(plain.stdout), json.loads(without_gate.stdout))

    def test_tier_gate_rejects_malformed_policy(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))

        field = "guard_policies.claim_tier_gates"
        for policy, location in (
            ([], field),
            (False, field),
            ("invalid", field),
            ({"t4": None}, f"{field}.t4"),
            ({"t4": []}, f"{field}.t4"),
            ({"t4": {"require_t3": None}}, f"{field}.t4.require_t3"),
            ({"t4": {"require_t3": 0}}, f"{field}.t4.require_t3"),
            ({"t4": {"require_t3": "false"}}, f"{field}.t4.require_t3"),
        ):
            with self.subTest(policy=policy):
                registry["guard_policies"]["claim_tier_gates"] = policy
                save_json(path, registry)
                result = run_cli("claim", "evaluate", str(repo), "--include-tier-gate")
                self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
                self.assertNotIn("Traceback", result.stderr)
                payload = json.loads(result.stdout)
                self.assertFalse(payload["passed"])
                self.assertIn(location, payload["error"])
                validate = run_cli("validate", str(repo))
                self.assertEqual(validate.returncode, 1, validate.stderr or validate.stdout)
                self.assertIn(payload["error"], json.loads(validate.stdout)["failures"])
                plain = run_cli("claim", "evaluate", str(repo))
                self.assertEqual(plain.returncode, 0, plain.stderr or plain.stdout)
                self.assertTrue(json.loads(plain.stdout)["passed"])

    def test_tier_gate_respects_configured_t4_policy(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        # A T4 claim with T3 evidence exercises whether the T3 checks run.
        registry["claims"][0]["tier"] = "T4"

        for require_t3 in (True, False):
            with self.subTest(require_t3=require_t3):
                registry["guard_policies"]["claim_tier_gates"] = {"t4": {"require_t3": require_t3}}
                save_json(path, registry)
                result = run_cli("claim", "evaluate", str(repo), "--include-tier-gate")
                self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
                self.assertNotIn("Traceback", result.stderr)
                report = json.loads(result.stdout)["claims"][0]["tier_gate"]
                self.assertFalse(report["passed"])
                self.assertEqual(report["requested_tier"], "T4")
                self.assertEqual("t3_passed_release_evidence" in report["checks"], require_t3)
                self.assertIn("t4_gate", report["checks"])


if __name__ == "__main__":
    unittest.main()
