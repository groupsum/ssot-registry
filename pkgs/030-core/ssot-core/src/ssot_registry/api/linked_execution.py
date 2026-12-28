"""Opt-in scheduling for independent commands in the linked CI gate."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any

Execute = Callable[[Path, str, dict[str, Any], dict[str, str]], dict[str, Any]]


def _tracked_files(root: Path) -> list[Path]:
    # Copy the working contents, never .git credentials, caches or the shared venv.
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", "."],
        cwd=root,
        capture_output=True,
        check=True,
    )
    files = [Path(os.fsdecode(name)) for name in listing.stdout.split(b"\0") if name]
    if not files:
        raise ValueError("Linked execution requires a tracked source tree")
    for path in files:
        source = root / path
        if not source.is_file() or source.resolve() != source:
            raise ValueError(f"Expected a regular tracked file: {path}")
    return files


def _workspace(root: Path, files: list[Path], work: Path) -> dict[str, str]:
    for path in files:
        dest = work / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / path, dest)
    # Resolve editable workspace packages from the private tree before site-packages.
    paths = [str(path) for path in sorted(work.glob("pkgs/*/*/src"))]
    if os.environ.get("PYTHONPATH"):
        paths.append(os.environ["PYTHONPATH"])
    tmp = work.parent / "tmp"
    tmp.mkdir()
    return {
        "PYTHONPATH": os.pathsep.join(paths),
        "TMPDIR": str(tmp),
        "TMP": str(tmp),
        "TEMP": str(tmp),
    }


def run_linked(
    root: Path,
    tests: list[dict[str, Any]],
    contracts: list[dict[str, Any]],
    workers: int,
    execute: Execute,
) -> list[dict[str, Any]]:
    """Share only identical executions in this invocation; keep one result per selection."""
    if not 1 <= workers <= 4:
        raise ValueError("SSOT_LINKED_WORKERS must be 0 (off) or between 1 and 4")
    groups: dict[str, list[int]] = {}
    for index, contract in enumerate(contracts):
        key = json.dumps(contract, sort_keys=True, allow_nan=False)
        groups.setdefault(key, []).append(index)
    files = _tracked_files(root)
    started = monotonic()
    print(
        f"SSOT linked: {len(tests)} IDs, {len(groups)} commands, {workers} workers",
        file=sys.stderr,
        flush=True,
    )

    def run_group(indices: list[int]) -> dict[str, Any]:
        first = indices[0]
        ids = [tests[index]["id"] for index in indices]
        start = monotonic()
        print(f"SSOT start {first + 1}: {json.dumps(ids)}", file=sys.stderr, flush=True)
        with TemporaryDirectory(prefix="ssot-linked-") as directory:
            work = Path(directory) / "repo"
            env = _workspace(root, files, work)
            contract = contracts[first]
            # CI enters through uv run --locked --all-packages. Use that interpreter
            # for nested pytest without concurrent syncs rewriting its environment.
            # Explicit contract environment values still take precedence in _execute.
            if (
                contract["argv"][:3] == ["uv", "run", "pytest"]
                and contract["cwd"] == "."
                and Path(sys.prefix).resolve() == (root / ".venv").resolve()
                and "UV_PROJECT_ENVIRONMENT" not in contract["env"]
            ):
                env.update(UV_PROJECT_ENVIRONMENT=sys.prefix, UV_NO_SYNC="1")
            result = execute(work, ids[0], contract, env)
        elapsed = round((monotonic() - start) * 1000)
        result.update(execution_test_id=ids[0], duration_ms=elapsed)
        for test_id in ids:
            print(
                f"SSOT {result['outcome']} {json.dumps(test_id)} in {elapsed}ms (command {first + 1})",
                file=sys.stderr,
                flush=True,
            )
        return result

    results: dict[int, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for indices, result in zip(
            groups.values(), pool.map(run_group, groups.values()), strict=True
        ):
            for index in indices:
                results[index] = deepcopy(result)
    print(
        f"SSOT linked finished in {monotonic() - started:.2f}s",
        file=sys.stderr,
        flush=True,
    )
    return [results[i] for i in range(len(tests))]
