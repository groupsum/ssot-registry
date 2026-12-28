from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.helpers import run_cli, temp_repo_from_fixture


class CliProfileSurfaceTests(unittest.TestCase):
    def test_profile_crud_and_evaluate_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        create_body = repo / "profile-body.txt"
        create_body.write_text("generated profile body from file", encoding="utf-8")
        update_body = repo / "profile-body-update.txt"
        update_body.write_text("updated profile body from file", encoding="utf-8")

        create = run_cli(
            "profile",
            "create",
            str(repo),
            "--id",
            "prf:http3-core",
            "--title",
            "HTTP/3 Core",
            "--description",
            "Core bundle",
            "--body-file",
            str(create_body),
            "--status",
            "active",
            "--kind",
            "capability",
            "--claim-tier",
            "T3",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
        )
        self.assertEqual(create.returncode, 0, create.stderr)

        get_result = run_cli("profile", "get", str(repo), "--id", "prf:http3-core")
        self.assertEqual(get_result.returncode, 0, get_result.stderr)
        get_payload = json.loads(get_result.stdout)
        self.assertEqual(get_payload["id"], "prf:http3-core")
        self.assertEqual(get_payload["body"], "generated profile body from file")

        list_result = run_cli("profile", "list", str(repo))
        self.assertEqual(list_result.returncode, 0, list_result.stderr)
        list_payload = json.loads(list_result.stdout)
        self.assertIsInstance(list_payload, list)
        ids = {row["id"] for row in list_payload}
        self.assertIn("prf:http3-core", ids)

        update = run_cli(
            "profile",
            "update",
            str(repo),
            "--id",
            "prf:http3-core",
            "--title",
            "HTTP/3 core updated",
            "--body-file",
            str(update_body),
        )
        self.assertEqual(update.returncode, 0, update.stderr)
        self.assertEqual(json.loads(update.stdout)["entity"]["body"], "updated profile body from file")

        link = run_cli("profile", "link", str(repo), "--id", "prf:http3-core", "--profile-ids", "prf:http3-core")
        self.assertNotEqual(link.returncode, 0, "self-cycle link should fail validation")

        evaluate = run_cli("profile", "evaluate", str(repo), "--profile-id", "prf:http3-core")
        self.assertEqual(evaluate.returncode, 0, evaluate.stderr)
        self.assertTrue(json.loads(evaluate.stdout)["profile"]["passed"])

        delete = run_cli("profile", "delete", str(repo), "--id", "prf:http3-core")
        self.assertEqual(delete.returncode, 0, delete.stderr)

    def test_profile_create_persists_explicit_feature_override_flags(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"
        cases = (
            ("prf:override-enabled", "--allow-feature-override-tier", True),
            ("prf:override-disabled", "--no-allow-feature-override-tier", False),
        )
        for profile_id, flag, expected in cases:
            with self.subTest(flag=flag):
                create = run_cli(
                    "profile", "create", str(repo), "--id", profile_id,
                    "--title", profile_id, "--kind", "capability",
                    "--claim-tier", "T3", "--feature-ids",
                    "feat:rfc.9000.connection-migration", flag,
                )
                self.assertEqual(create.returncode, 0, create.stderr or create.stdout)

                get_result = run_cli("profile", "get", str(repo), "--id", profile_id)
                self.assertEqual(get_result.returncode, 0, get_result.stderr)
                payload = json.loads(get_result.stdout)
                self.assertEqual(payload["id"], profile_id)
                self.assertIs(payload["evaluation"]["allow_feature_override_tier"], expected)

    def test_boundary_add_profile_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        run_cli(
            "profile",
            "create",
            str(repo),
            "--id",
            "prf:http3-core",
            "--title",
            "HTTP/3 Core",
            "--description",
            "Core bundle",
            "--status",
            "active",
            "--kind",
            "capability",
            "--claim-tier",
            "T3",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
        )
        create_boundary = run_cli("boundary", "create", str(repo), "--id", "bnd:cli.profiles", "--title", "Boundary with profile")
        self.assertEqual(create_boundary.returncode, 0, create_boundary.stderr)

        add_profile = run_cli(
            "boundary",
            "add-profile",
            str(repo),
            "--id",
            "bnd:cli.profiles",
            "--profile-ids",
            "prf:http3-core",
        )
        self.assertEqual(add_profile.returncode, 0, add_profile.stderr)

        remove_profile = run_cli(
            "boundary",
            "remove-profile",
            str(repo),
            "--id",
            "bnd:cli.profiles",
            "--profile-ids",
            "prf:http3-core",
        )
        self.assertEqual(remove_profile.returncode, 0, remove_profile.stderr)

        freeze = run_cli("boundary", "freeze", str(repo), "--boundary-id", "bnd:cli.profiles")
        self.assertEqual(freeze.returncode, 0, freeze.stderr)

    def test_profile_unlink_and_verify_surface(self) -> None:
        temp_dir = temp_repo_from_fixture("repo_valid")
        self.addCleanup(temp_dir.cleanup)
        repo = Path(temp_dir.name) / "repo"

        create_primary = run_cli(
            "profile",
            "create",
            str(repo),
            "--id",
            "prf:cli.primary",
            "--title",
            "Primary profile",
            "--description",
            "Primary bundle",
            "--status",
            "active",
            "--kind",
            "capability",
            "--claim-tier",
            "T3",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
        )
        self.assertEqual(create_primary.returncode, 0, create_primary.stderr)
        self.assertTrue(json.loads(create_primary.stdout)["passed"])

        create_nested = run_cli(
            "profile",
            "create",
            str(repo),
            "--id",
            "prf:cli.nested",
            "--title",
            "Nested profile",
            "--description",
            "Nested bundle",
            "--status",
            "active",
            "--kind",
            "capability",
            "--claim-tier",
            "T3",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
        )
        self.assertEqual(create_nested.returncode, 0, create_nested.stderr)
        self.assertTrue(json.loads(create_nested.stdout)["passed"])

        link = run_cli(
            "profile",
            "link",
            str(repo),
            "--id",
            "prf:cli.primary",
            "--feature-ids",
            "feat:rfc.9000.connection-migration",
            "--profile-ids",
            "prf:cli.nested",
        )
        self.assertEqual(link.returncode, 0, link.stderr)
        self.assertTrue(json.loads(link.stdout)["passed"])

        unlink = run_cli(
            "profile",
            "unlink",
            str(repo),
            "--id",
            "prf:cli.primary",
            "--profile-ids",
            "prf:cli.nested",
        )
        self.assertEqual(unlink.returncode, 0, unlink.stderr)
        unlink_payload = json.loads(unlink.stdout)
        self.assertTrue(unlink_payload["passed"])
        self.assertEqual(unlink_payload["entity"]["profile_ids"], [])
        self.assertIn("feat:rfc.9000.connection-migration", unlink_payload["entity"]["feature_ids"])

        get_after_unlink = run_cli("profile", "get", str(repo), "--id", "prf:cli.primary")
        self.assertEqual(get_after_unlink.returncode, 0, get_after_unlink.stderr)
        after_unlink_payload = json.loads(get_after_unlink.stdout)
        self.assertEqual(after_unlink_payload["profile_ids"], [])

        verify = run_cli("profile", "verify", str(repo), "--profile-id", "prf:cli.nested")
        self.assertEqual(verify.returncode, 0, verify.stderr)
        verify_payload = json.loads(verify.stdout)
        self.assertTrue(verify_payload["passed"])
        self.assertTrue(verify_payload["profile"]["passed"])


if __name__ == "__main__":
    unittest.main()
