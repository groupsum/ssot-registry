from __future__ import annotations

import argparse
from pathlib import Path

from ssot_registry.api import validate_registry
from ssot_registry.util.fs import resolve_registry_path
from ssot_registry.util.jsonio import save_json


def register_validate(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "validate",
        help="Check registry integrity and guard compliance.",
        description="Validate an SSOT repository or registry file and report schema, linkage, and guard failures.",
    )
    parser.add_argument("path", nargs="?", default=".", help="Repository root or registry file to validate.")
    parser.add_argument("--write-report", action="store_true", help="Write the validation report under `.ssot/reports` for later review.")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> dict[str, object]:
    if args.all_registries:
        from ssot_registry.api.workspace_views import validate_workspace

        return validate_workspace(args.workspace, write_report=args.write_report)
    report = dict(validate_registry(args.path))
    if args.write_report:
        repo_root = resolve_registry_path(Path(args.path).resolve()).parent.parent
        output_path = repo_root / ".ssot" / "reports" / "validation.report.json"
        save_json(output_path, report)
        report["report_path"] = output_path.as_posix()
    return report
