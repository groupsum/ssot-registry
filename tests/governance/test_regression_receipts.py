"""Check the December regression receipts against their recorded observations."""

import hashlib
import json
from pathlib import Path

from ssot_registry.guards.claim_tier_gates import ROBUSTNESS_DIMENSIONS

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / ".ssot/evidence/regression-2026-12"


def test_regression_receipts() -> None:
    corpus = (REPORTS / "corpus.json").read_bytes()
    observations = json.loads(corpus)
    executions = observations["linked_cases"]
    digest = hashlib.sha256(corpus).hexdigest()
    passed = [case for run in observations["pytest"] for case in run["passed_cases"]]
    registry = json.loads((ROOT / ".ssot/registry.json").read_bytes())
    evidence = {row["id"]: row for row in registry["evidence"]}
    for test, case in executions.items():
        assert case["test_id"] == test
        assert case["outcome"] == "passed"
        assert case["returncode"] == case["expected_exit_code"]
    for path in REPORTS.glob("*.json"):
        if path.name == "corpus.json":
            continue
        receipt = json.loads(path.read_bytes())
        assert receipt["corpus_sha256"] == digest
        assert receipt["passed"] is True
        row = evidence[receipt["evidence_id"]]
        assert row["tier"] == receipt["tier"]
        if row["tier"] == "T2":
            assert receipt["robustness_dimensions"] == row["robustness_dimensions"]
            assert set(row["robustness_dimensions"]) <= ROBUSTNESS_DIMENSIONS
            assert receipt["source_evidence_ids"] == row["source_evidence_ids"]
        assert set(receipt["test_ids"]) <= set(row["test_ids"])
        assert set(receipt["claim_ids"]) <= set(row["claim_ids"])
        assert receipt["test_ids"] and set(receipt["test_ids"]) <= executions.keys()
        for file in receipt.get("regression_files", []):
            module = file.removesuffix(".py").replace("/", ".")
            assert any(
                case.startswith((module + ".", module + "::")) for case in passed
            ), file
        if receipt["tier"] == "T3":
            assert row["release_context"] == receipt["certified_scope"]
            snapshot = (ROOT / receipt["snapshot"]).read_bytes()
            assert hashlib.sha256(snapshot).hexdigest() == receipt["snapshot_sha256"]
            frozen = json.loads(snapshot)
            assert frozen["release"]["id"] == receipt["release_id"]
            assert set(receipt["claim_ids"]) <= {c["id"] for c in frozen["claims"]}
