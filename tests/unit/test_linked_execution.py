from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from ssot_registry.api.linked_execution import run_linked
from ssot_registry.api.test_execution import run_tests


def _test(name: str, code: str, **changes: object) -> dict[str, object]:
    return {
        "id": name,
        "title": name.upper(),
        "kind": "unit",
        "path": name + ".py",
        "execution": {
            "mode": "command",
            "argv": ["python", "-c", code],
            "cwd": ".",
            "env": {},
            "timeout_seconds": 10,
            "success": {"type": "exit_code", "expected": 0},
            **changes,
        },
    }


def _repo(root: Path, rows: list[dict[str, object]]) -> list[str]:
    registry = root / ".ssot" / "registry.json"
    registry.parent.mkdir()
    registry.write_text(json.dumps({"tests": rows}), encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "marker").write_text("input", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    return [str(row["id"]) for row in rows]


def test_contract_identity_and_evidence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = "import uuid,sys; print(uuid.uuid4()); print('details', file=sys.stderr); sys.exit(2)"
    ids = _repo(
        tmp_path,
        [
            _test("first", code),
            _test("different-cwd", code, cwd="sub"),
            _test("different-env", code, env={"TOKEN": "private-value"}),
            _test("alias", code),
            _test("different-timeout", code, timeout_seconds=11),
            _test("expected", code, success={"type": "exit_code", "expected": 2}),
            _test("different-argv", code + "\n"),
        ],
    )
    output = tmp_path / "report.json"
    report = run_tests(tmp_path, test_ids=ids, linked_workers=2, evidence_output=output)
    assert not report["passed"]
    evidence = json.loads(output.read_text(encoding="utf-8"))
    assert evidence["summary"] == {"total": 7, "passed": 1, "failed": 6, "skipped": 0}
    cases = evidence["cases"]
    assert evidence["resolved_test_ids"] == [case["test_id"] for case in cases] == ids
    assert len({case["stdout"] for case in cases}) == 6
    assert cases[0]["stdout"] == cases[3]["stdout"]
    assert cases[3]["execution_test_id"] == "first"
    assert cases[5]["outcome"] == "passed"
    for name, case in zip(ids, cases, strict=True):
        assert (case["nodeid"], case["title"], case["path"]) == (
            name,
            name.upper(),
            name + ".py",
        )
        assert case["stderr"].strip() == "details"
        assert case["returncode"] == 2
        assert case["duration_ms"] >= 0
    logs = capsys.readouterr()
    assert not logs.out and "private-value" not in logs.err
    assert "SSOT start" in logs.err and 'SSOT failed "alias" in ' in logs.err


def test_isolated_commands_overlap_and_leave_source_untouched(tmp_path: Path) -> None:
    # The rendezvous fails if the two commands are serialized.
    code = """
import os, tempfile, time
from pathlib import Path
root = Path.cwd()
assert not (root / 'untracked').exists()
marker = root / 'sub' / 'marker'
assert marker.read_text() == 'input'
marker.write_text(os.environ['NAME'])
print(root)
print(tempfile.gettempdir())
signal = Path(os.environ['SIGNAL'])
(signal / os.environ['NAME']).touch()
for _ in range(200):
    if len(list(signal.iterdir())) == 2:
        break
    time.sleep(.02)
else:
    raise RuntimeError('no concurrent peer')
assert marker.read_text() == os.environ['NAME']
"""
    signal = tmp_path / "signal"
    signal.mkdir()
    ids = _repo(
        tmp_path,
        [
            _test(name, code, env={"NAME": name, "SIGNAL": str(signal)})
            for name in ("a", "b")
        ],
    )
    (tmp_path / "untracked").touch()
    report = run_tests(tmp_path, test_ids=ids, linked_workers=2)
    assert report["passed"], report
    first, second = (case["stdout"].splitlines() for case in report["cases"])
    assert first[0] != second[0] and first[1] != second[1]
    assert all(not Path(path).exists() for path in first + second)
    assert (tmp_path / "sub" / "marker").read_text() == "input"


def test_timeout_preserves_output_and_remaining_cases(tmp_path: Path) -> None:
    slow = "import time; print('started', flush=True); time.sleep(10)"
    ids = _repo(
        tmp_path,
        [
            _test("slow", slow, timeout_seconds=1),
            _test("alias", slow, timeout_seconds=1),
            _test("ok", "pass"),
        ],
    )
    output = tmp_path / "timeout.json"
    report = run_tests(tmp_path, test_ids=ids, linked_workers=1, evidence_output=output)
    assert report["summary"]["failed"] == 2
    cases = json.loads(output.read_text(encoding="utf-8"))["cases"]
    for case in cases[:2]:
        assert case["returncode"] is None and case["outcome"] == "failed"
        assert case["stdout"].strip() == "started"
        assert "timed out" in case["stderr"]
    assert cases[2]["outcome"] == "passed"


def test_serial_default_and_worker_limits(tmp_path: Path) -> None:
    code = "import uuid; print(uuid.uuid4())"
    ids = _repo(tmp_path, [_test("one", code), _test("two", code)])
    for workers in (-1, 5):
        with pytest.raises(ValueError, match="SSOT_LINKED_WORKERS"):
            run_tests(tmp_path, test_ids=ids, linked_workers=workers)
    cases = run_tests(tmp_path, test_ids=ids)["cases"]
    assert cases[0]["stdout"] != cases[1]["stdout"]


def test_nested_uv_pytest_reuses_prepared_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = ["uv", "run", "pytest", "test_example.py"]
    rows = [_test("prepared", "", argv=argv), _test("explicit", "", argv=argv)]
    _repo(tmp_path, rows)
    contracts = [
        {"argv": argv, "cwd": ".", "env": {"UV_CACHE_DIR": ".uv-cache"}},
        {"argv": argv, "cwd": ".", "env": {"UV_PROJECT_ENVIRONMENT": ".other"}},
    ]

    def capture(
        root: Path, name: str, contract: dict[str, object], env: dict[str, str]
    ) -> dict[str, object]:
        assert contract["argv"] == argv
        assert str(root) != str(tmp_path)
        if name == "prepared":
            assert env["UV_PROJECT_ENVIRONMENT"] == sys.prefix
            assert env["UV_NO_SYNC"] == "1"
        else:
            assert "UV_PROJECT_ENVIRONMENT" not in env and "UV_NO_SYNC" not in env
        return {"outcome": "passed"}

    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))
    run_linked(tmp_path, rows, contracts, 2, capture)
