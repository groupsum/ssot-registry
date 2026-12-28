"""Integration coverage for inherited packs and disposable proof graphs."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from ssot_contracts.values import record, records, strings
from ssot_pack_contracts import InvalidPackManifestError, load_pack_manifest
from ssot_registry.api.load import load_registry
from ssot_registry.api.pack_execution import compose_pack, run_pack
from ssot_registry.api.validate import validate_registry
from ssot_registry.util.errors import ValidationError

from tests.integration.test_cli_pack import _write_shared_id_pack

Provider = tuple[str, Path, dict[str, Any]]


@pytest.fixture
def provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Provider]:
    import sys

    name = "test_proof_pack"
    _write_shared_id_pack(
        tmp_path, package_name=name, dist_name="test-proof-pack", pack_id="pack:proof"
    )
    path = tmp_path / name / "metadata.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["proof_graph"] = {
        "features": [
            {"id": "feat:proof", "title": "Feature", "spec_ids": ["spc:0001"]}
        ],
        "claims": [
            {"id": "clm:proof", "title": "Claim", "feature_ids": ["feat:proof"]}
        ],
        "tests": [
            {
                "id": "tst:proof",
                "title": "Test",
                "claim_ids": ["clm:proof"],
                "binding": "package-module",
            }
        ],
        "evidence_requirements": [
            {"id": "evd:proof", "title": "Plan", "test_ids": ["tst:proof"]}
        ],
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        yield name, path, data
    finally:
        sys.modules.pop(name, None)


def test_inherited_proof_graph(provider: Provider) -> None:
    name, _, _ = provider
    pin = load_pack_manifest(name)["metadata"]["version"]
    with compose_pack(name, pin=pin) as folder:
        assert validate_registry(folder)["passed"]
        registry = load_registry(folder)[2]
        (feature,) = records(registry["features"])
        (spec,) = [row for row in records(registry["specs"]) if row["id"] in strings(feature["spec_ids"])]
        assert spec["source_document_id"] == "spc:0001"
        assert spec["adr_ids"] != ["adr:0001"]
        assert feature["claim_ids"] == ["clm:proof"]
        assert record(records(registry["tests"])[0]["execution"])["argv"] == ["python", "-I", "-m", name]
        assert records(registry["evidence"])[0]["status"] == "planned"
        assert records(registry["claims"])[0]["test_ids"] == ["tst:proof"]
    assert not folder.exists()


@pytest.mark.parametrize("issue", ["duplicate", "dangling", "injected", "empty"])
def test_reject_invalid_graph(provider: Provider, issue: str) -> None:
    name, path, data = provider
    graph = data["proof_graph"]
    if issue == "duplicate":
        graph["tests"] *= 2
    elif issue == "dangling":
        graph["features"][0]["spec_ids"] = ["spc:1234"]
    elif issue == "injected":
        graph["tests"][0]["execution"] = {"argv": ["untrusted"]}
    else:
        graph["claims"] = []
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(InvalidPackManifestError):
        load_pack_manifest(name)


def test_wrong_pin_and_incomplete_report(provider: Provider, tmp_path: Path) -> None:
    name, _, _ = provider
    pin = load_pack_manifest(name)["metadata"]["version"]
    with patch("ssot_registry.api.pack_execution.run_resolved_test_rows") as run:
        with pytest.raises(ValidationError, match="pinned"):
            run_pack(tmp_path, name, pin="bad")
        run.assert_not_called()
        run.return_value = {"passed": True, "cases": []}
        with pytest.raises(ValidationError, match="Incomplete"):
            run_pack(tmp_path, name, pin=pin)
        run.assert_called_once()
        assert run.call_args.args[0] == tmp_path.resolve()
        assert not (tmp_path / ".ssot").exists()


def test_failed_case_never_certifies_evidence(provider: Provider, tmp_path: Path) -> None:
    name, _, _ = provider
    pin = load_pack_manifest(name)["metadata"]["version"]
    with patch("ssot_registry.api.pack_execution.run_resolved_test_rows") as run:
        run.return_value = {
            "passed": True,
            "cases": [{"test_id": "tst:proof", "outcome": "failed"}],
        }
        result = run_pack(tmp_path, name, pin=pin)
    assert not result["passed"]
    assert result["evidence"] == [
        {"id": "evd:proof", "outcomes": {"tst:proof": "failed"}}
    ]
