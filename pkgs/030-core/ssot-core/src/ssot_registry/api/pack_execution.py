"""Compose inherited evidence requirements in an ephemeral SSOT registry."""

from __future__ import annotations

import json
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from ssot_contracts.values import records
from ssot_pack_contracts import load_pack_manifest

from ssot_registry.util.errors import ValidationError
from ssot_registry.util.jsonio import stable_json_dumps

from .documents import _validate_and_save
from .init import initialize_repo
from .load import load_registry
from .packs import _check_pin, sync_pack
from .test_execution import run_resolved_test_rows


def _link(registry: dict, root: Path, package: str, graph: dict, pack_id: str) -> None:
    specs = {
        row["source_document_id"]: row["id"]
        for row in registry["specs"]
        if row.get("source_pack_id") == pack_id
    }
    features, claims, tests = {}, {}, {}
    origin = "extension-pack"
    for row in graph["features"]:
        features[row["id"]] = {
            **row,
            "spec_ids": [specs[key] for key in row["spec_ids"]],
            "origin": origin,
            "description": row["title"],
            "body": row["title"],
            "implementation_status": "partial",
            "lifecycle": {
                "stage": "active",
                "replacement_feature_ids": [],
                "note": None,
            },
            "plan": {
                "horizon": "backlog",
                "slot": None,
                "target_claim_tier": None,
                "target_lifecycle_stage": "active",
            },
            "claim_ids": [],
            "test_ids": [],
            "requires": [],
            "parent_feature_ids": [],
        }
    for row in graph["claims"]:
        claims[row["id"]] = {
            **row,
            "origin": origin,
            "tier": "T0",
            "kind": "conformance",
            "status": "declared",
            "description": row["title"],
            "test_ids": [],
            "evidence_ids": [],
            "depends_on_claim_ids": [],
        }
        for key in row["feature_ids"]:
            features[key]["claim_ids"].append(row["id"])
    for row in graph["tests"]:
        key = row["id"]
        for claim in row["claim_ids"]:
            claims[claim]["test_ids"].append(key)
        parents = sorted(
            {f for cid in row["claim_ids"] for f in claims[cid]["feature_ids"]}
        )
        for parent in parents:
            features[parent]["test_ids"].append(key)
        tests[key] = {
            "id": key,
            "title": row["title"],
            "origin": origin,
            "status": "planned",
            "kind": "conformance",
            "path": ".ssot/pack-binding.json",
            "body": row["title"],
            "claim_ids": row["claim_ids"],
            "feature_ids": parents,
            "evidence_ids": [],
            "execution": {
                "mode": "command",
                "argv": ["python", "-I", "-m", package],
                "env": {"SSOT_PACK_TEST_ID": key},
                "cwd": ".",
                "timeout_seconds": 1800,
                "success": {"type": "exit_code", "expected": 0},
            },
        }
    (root / ".ssot/pack-binding.json").write_text(
        stable_json_dumps({"package": package, "graph": graph}), encoding="utf-8"
    )
    for row in graph["evidence_requirements"]:
        parents = sorted(
            {cid for tid in row["test_ids"] for cid in tests[tid]["claim_ids"]}
        )
        for tid in row["test_ids"]:
            tests[tid]["evidence_ids"].append(row["id"])
        for cid in parents:
            claims[cid]["evidence_ids"].append(row["id"])
        path = f".ssot/evidence/{row['id'][4:]}.json"
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(stable_json_dumps(row), encoding="utf-8")
        registry["evidence"].append(
            {
                **row,
                "origin": origin,
                "status": "planned",
                "kind": "plan",
                "tier": "T0",
                "body": row["title"],
                "path": path,
                "claim_ids": parents,
            }
        )
    for section, rows in (("features", features), ("claims", claims), ("tests", tests)):
        registry[section].extend(rows.values())


@contextmanager
def compose_pack(package: str, *, pin: str) -> Generator[Path, None, None]:
    """The caller selects a trusted installed package. Composition never edits the checkout."""
    if not pin or not isinstance(pin, str):
        raise ValidationError("A nonempty distribution pin is required")
    manifest = load_pack_manifest(package)
    metadata = manifest["metadata"]
    _check_pin(metadata, pin)
    if "proof_graph" not in metadata:
        raise ValidationError("Pack has no proof graph")
    with TemporaryDirectory(prefix="ssot-pack-") as directory:
        root = Path(directory)
        initialize_repo(root, "repo:pack-verification", "Pack verification", "0.1.0")
        sync = sync_pack(root, package, pin=pin)
        if not sync["passed"]:
            raise ValidationError(str(sync["failures"]))
        registry_path, repo, registry = load_registry(root)
        _link(
            registry, repo, package, metadata["proof_graph"], metadata["origin"]["id"]
        )
        _validate_and_save(registry_path, repo, registry, "composing pack proof graph")
        yield root


def run_pack(checkout: Path, package: str, *, pin: str) -> dict:
    """Execute installed bindings once against the real checkout, with no recursive bootstrap."""
    with compose_pack(package, pin=pin) as root:
        _, _, registry = load_registry(root)
        binding = json.loads(
            (root / ".ssot/pack-binding.json").read_text(encoding="utf-8")
        )
        by_id = {row["id"]: row for row in records(registry["tests"])}
        tests = [by_id[row["id"]] for row in binding["graph"]["tests"]]
        report = run_resolved_test_rows(
            checkout.resolve(strict=True),
            target={"kind": "pack", "package": package, "version": pin},
            tests=tests,
        )
        expected = [row["id"] for row in tests]
        if not expected or [case["test_id"] for case in report["cases"]] != expected:
            raise ValidationError("Incomplete pack execution")
        cases = {case["test_id"]: case["outcome"] for case in report["cases"]}
        report["evidence"] = [
            {"id": row["id"], "outcomes": {key: cases[key] for key in row["test_ids"]}}
            for row in binding["graph"]["evidence_requirements"]
        ]
        report["passed"] = report["passed"] and all(
            value == "passed" for value in cases.values()
        )
        return report
