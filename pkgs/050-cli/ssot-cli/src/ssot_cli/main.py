from __future__ import annotations

import argparse
import re
import sys
import tomllib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import distributions as package_distributions
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

from ssot_contracts.generated.python.cli_metadata import OUTPUT_FORMATS
from ssot_registry.util.errors import GuardError, RegistryError, ValidationError
from ssot_registry.util.formatting import render_payload

from .adr_cmd import register_adr
from .boundary_cmd import register_boundary
from .campaign_cmd import register_campaign
from .claim_cmd import register_claim
from .config_cmd import register_config
from .conformance_cmd import register_conformance
from .evidence_cmd import register_evidence
from .feature_cmd import register_feature
from .graph_cmd import register_graph
from .init_cmd import register_init
from .issue_cmd import register_issue
from .leases_cmd import register_leases
from .maturity_cmd import register_maturity
from .pack_cmd import register_pack
from .profile_cmd import register_profile
from .registry_cmd import register_registry
from .release_cmd import register_release
from .repo_watch_cmd import register_repo_watch
from .risk_cmd import register_risk
from .spec_cmd import register_spec
from .test_cmd import register_test
from .upgrade_cmd import register_upgrade
from .validate_cmd import register_validate
from .worker_cmd import register_worker
from .workspace_cmd import register_docs, register_workspace

_PACKAGE_NAME = "ssot-cli"
_PYPROJECT_PATH = Path(__file__).resolve().parents[2] / "pyproject.toml"
_WORKSPACE_INDEX = _PYPROJECT_PATH.parents[3] / "index.toml"
_VERSION_PATTERN = re.compile(r'^version\s*=\s*"(?P<version>[^"]+)"\s*$')
_NAME_PATTERN = re.compile(r'^name\s*=\s*"(?P<name>[^"]+)"\s*$')


def _default_prog() -> str:
    executable = Path(sys.argv[0]).name
    for suffix in (".exe", ".py"):
        if executable.endswith(suffix):
            executable = executable[: -len(suffix)]
            break
    if executable in {"", "__main__", "-m"}:
        return "ssot-registry"
    return executable


def _read_project_field_from_pyproject(field_pattern: re.Pattern[str], pyproject_path: Path) -> str:
    in_project_section = False

    for line in pyproject_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()

        if stripped.startswith("[") and stripped.endswith("]"):
            in_project_section = stripped == "[project]"
            continue

        if not in_project_section:
            continue

        match = field_pattern.match(stripped)
        if match is not None:
            return next(value for value in match.groupdict().values() if value is not None)

    raise RuntimeError(f"Unable to locate requested [project] field in {pyproject_path}")


def _read_version_from_pyproject(pyproject_path: Path = _PYPROJECT_PATH) -> str:
    return _read_project_field_from_pyproject(_VERSION_PATTERN, pyproject_path)


def _cli_version() -> str:
    if _PYPROJECT_PATH.exists():
        return _read_version_from_pyproject()
    try:
        return package_version(_PACKAGE_NAME)
    except PackageNotFoundError:
        return _read_version_from_pyproject()


def _normalize_distribution_name(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def _installed_ssot_package_versions() -> list[tuple[str, str]]:
    packages: dict[str, str] = {}
    for distribution in package_distributions():
        try:
            name = distribution.metadata["Name"]
        except KeyError:
            continue
        if not name:
            continue
        normalized_name = _normalize_distribution_name(name)
        if normalized_name.startswith("ssot-"):
            packages[normalized_name] = distribution.version
    return sorted(packages.items())


def _source_tree_ssot_package_versions() -> list[tuple[str, str]]:
    if not _PYPROJECT_PATH.is_file() or not _WORKSPACE_INDEX.is_file():
        return []

    packages: dict[str, str] = {}
    index = tomllib.loads(_WORKSPACE_INDEX.read_text(encoding="utf-8"))
    for member in index["packages"]:
        if member["ecosystem"] != "pypi":
            continue
        pyproject_path = _WORKSPACE_INDEX.parent / member["path"] / "pyproject.toml"
        name = _read_project_field_from_pyproject(_NAME_PATTERN, pyproject_path)
        normalized_name = _normalize_distribution_name(name)
        if normalized_name.startswith("ssot-"):
            packages[normalized_name] = _read_version_from_pyproject(pyproject_path)
    return sorted(packages.items())


def _ssot_package_versions() -> list[tuple[str, str]]:
    packages = dict(_installed_ssot_package_versions())
    packages.update(_source_tree_ssot_package_versions())
    if _PACKAGE_NAME not in packages:
        packages[_PACKAGE_NAME] = _cli_version()
    return sorted(packages.items())


def _version_report(prog: str) -> str:
    lines = [f"{prog} package versions:"]
    lines.extend(f"{name} {version}" for name, version in _ssot_package_versions())
    return "\n".join(lines)


class _VersionReportAction(argparse.Action):
    def __init__(
        self,
        option_strings: list[str],
        dest: str = argparse.SUPPRESS,
        **kwargs: Any,  # noqa: ANN401 - Forward the wrapped callable signature.
    ) -> None:
        super().__init__(option_strings=option_strings, dest=dest, nargs=0, **kwargs)

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        parser._print_message(_version_report(parser.prog) + "\n", sys.stdout)
        parser.exit()


def build_parser(*, prog: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog or _default_prog(),
        allow_abbrev=False,
        description=(
            "Operate an SSOT registry that tracks architecture documents, scoped delivery boundaries, "
            "implementation features, verification artifacts, and publication-ready releases."
        ),
    )
    parser.add_argument(
        "--version",
        action=_VersionReportAction,
        help="Print installed SSOT package versions and exit.",
    )
    parser.add_argument(
        "--output-format",
        default="json",
        choices=OUTPUT_FORMATS,
        help="Render command results as this format for operators or downstream tooling.",
    )
    parser.add_argument(
        "--output-file",
        default=None,
        help="Write the rendered command output to this file instead of only printing to stdout.",
    )
    parser.add_argument("--workspace", help="Workspace root directory or workspace.json path.")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--registry", help="Select a workspace registry by ID, or use root.")
    selection.add_argument("--all-registries", action="store_true", help="Select every registry for an aggregate operation.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    register_init(subparsers)
    register_validate(subparsers)
    register_upgrade(subparsers)
    register_config(subparsers)
    register_campaign(subparsers)
    register_leases(subparsers)
    register_maturity(subparsers)
    register_repo_watch(subparsers)
    register_worker(subparsers)
    register_adr(subparsers)
    register_spec(subparsers)
    register_feature(subparsers)
    register_profile(subparsers)
    register_test(subparsers)
    register_issue(subparsers)
    register_pack(subparsers)
    register_claim(subparsers)
    register_conformance(subparsers)
    register_evidence(subparsers)
    register_risk(subparsers)
    register_boundary(subparsers)
    register_release(subparsers)
    register_graph(subparsers)
    register_registry(subparsers)
    register_docs(subparsers)
    register_workspace(subparsers)
    return parser


def _print(payload: object, output_format: str) -> None:
    print(render_payload(payload, output_format), end="")


def _suppress_path_defaults(parser: argparse.ArgumentParser) -> None:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in action.choices.values():
                _suppress_path_defaults(child)
        elif action.dest in {"path", "path_or_command"} and not action.option_strings and action.nargs == "?":
            action.default = None


def _resolve_target(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from ssot_registry.api.workspace import load_workspace, workspace_root
    from ssot_registry.util.fs import resolve_registry_path

    command = args.command
    target_name = "path"
    if hasattr(args, "path_or_command") and args.path_or_command != "migrate":
        target_name = "path_or_command"
    path = getattr(args, target_name, None)
    if path is not None and (args.registry or args.all_registries):
        parser.error("A registry selector cannot be combined with a positional path")
    if args.all_registries:
        allowed = (
            command in {"validate", "upgrade"}
            or (command == "docs" and args.docs_command == "sync" and args.catalog_digest is None)
            or (command == "registry" and args.registry_command == "export")
            or (command == "graph" and args.graph_command == "export")
        )
        if not allowed:
            parser.error("--all-registries is unavailable for this operation")
        if command == "upgrade" and args.sync_docs:
            parser.error("Run --all-registries docs sync separately from a workspace upgrade")
        return
    if command == "workspace":
        if args.registry:
            parser.error("workspace commands take --workspace instead of --registry")
        return
    if command == "docs":
        if args.docs_command == "sync" and args.catalog_digest and args.registry == "root":
            parser.error("--catalog-digest selects a child catalog")
        return
    if command == "upgrade" and args.dry_run:
        parser.error("Use --all-registries upgrade --dry-run for an upgrade preview")
    if args.registry:
        if command == "init" or not hasattr(args, target_name):
            parser.error("This operation requires an exact path or does not take a registry")
        selected, _ = load_workspace(args.workspace).registry(args.registry)
        setattr(args, target_name, str(selected.parent.parent))
        return
    if not hasattr(args, target_name):
        return
    if args.workspace:
        root = workspace_root(args.workspace)
        if path is None:
            setattr(args, target_name, str(root))
            return
        candidate = Path(path).resolve() if command == "init" else resolve_registry_path(path).resolve()
        if not candidate.is_relative_to(root):
            raise ValidationError(f"Target is outside the selected workspace: {candidate}")
    setattr(args, target_name, path or ".")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    _suppress_path_defaults(parser)
    args = parser.parse_args(argv)

    try:
        _resolve_target(parser, args)
        payload = args.func(args)
    except (RegistryError, ValidationError, GuardError, ValueError, FileNotFoundError) as exc:
        _print({"passed": False, "error": str(exc)}, args.output_format)
        return 1

    rendered = render_payload(payload, args.output_format)
    if args.output_file is not None:
        path = Path(args.output_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        newline = "" if args.output_format.lower() == "csv" else None
        path.write_text(rendered, encoding="utf-8", newline=newline)
    print(rendered, end="")
    if isinstance(payload, dict):
        return 0 if payload.get("passed", True) else 1
    return 0
