from __future__ import annotations

import json
from pathlib import Path

import pytest
from ssot_registry.api import validate_registry
from ssot_registry.util.jsonio import stable_json_dumps

from tests.helpers import run_cli, temp_repo_from_fixture


@pytest.mark.parametrize("mode", ["release", "claim", "mixed", "mixed_feature", "valid"])
def test_release_coverage_handles_invalid_link_ids(mode: str) -> None:
    with temp_repo_from_fixture("repo_valid") as tmp:
        repo = Path(tmp) / "repo"
        path = repo / ".ssot" / "registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        release = registry["releases"][0]
        feature = registry["features"][0]
        claim = registry["claims"][0]
        valid_links = release["claim_ids"][:]
        coverage = f"releases.{release['id']} has no claim coverage for boundary feature {feature['id']}"
        field = f"releases.{release['id']}.claim_ids"
        if mode == "release":
            release["claim_ids"] = [123]
        elif mode == "claim":
            feature["claim_ids"] = []
            claim["feature_ids"] = [123]
            field = f"claims.{claim['id']}.feature_ids"
        elif mode == "mixed":
            release["claim_ids"] = [123, *valid_links]
        elif mode == "mixed_feature":
            claim["feature_ids"] = [123, feature["id"]]
            field = f"claims.{claim['id']}.feature_ids"

        # A second release should still be evaluated even if the first has invalid IDs.
        if mode == "mixed":
            registry["releases"].append({**release, "id": "rel:1.2.1", "claim_ids": []})
        path.write_text(stable_json_dumps(registry), encoding="utf-8")
        before = path.read_bytes()
        report = validate_registry(repo)
        cli = run_cli("validate", str(repo))
        assert "Traceback" not in cli.stderr
        payload = json.loads(cli.stdout)
        assert path.read_bytes() == before
        if mode == "valid":
            assert report["passed"], report
            assert cli.returncode == 0
            assert payload["passed"]
        else:
            assert not report["passed"]
            assert cli.returncode == 1
            assert not payload["passed"]
            for result in (report, payload):
                failures = result["failures"]
                assert f"{field} must be a list of strings" in failures
                assert f"{field} contains a non-normalized id 123" in failures
                assert (coverage in failures) == (mode in {"release", "claim"})
                if mode == "mixed":
                    assert f"releases.rel:1.2.1 has no claim coverage for boundary feature {feature['id']}" in failures
