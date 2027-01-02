"""Compare literal CLI invocations with the manifest without importing test modules."""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPERS = {
    "run_cli",
    "_run_ok",
    "_run_error",
    "_result",
    "_list_issues",
    "_cli",
    "_run_cli_with_package",
}
VALUE_GLOBALS = {"--output-file", "--output-format", "--registry", "--workspace"}


@dataclass
class Audit:
    sites: int = 0
    paths: set[str] = field(default_factory=set)
    pairs: set[tuple[str, str]] = field(default_factory=set)
    globals_seen: set[str] = field(default_factory=set)
    unresolved: list[str] = field(default_factory=list)


def literal(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        prefix = node.values[0]
        if (
            isinstance(prefix, ast.Constant)
            and isinstance(prefix.value, str)
            and prefix.value.startswith("--")
            and "=" in prefix.value
        ):
            return prefix.value
    return None


def inspect_calls(
    source: Path, flags: dict[str, list[str]], global_flags: set[str], audit: Audit
) -> None:
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = getattr(call.func, "id", getattr(call.func, "attr", None))
        if name not in HELPERS:
            continue
        tokens = [literal(arg) for arg in call.args]
        if "--help" in tokens or "-h" in tokens:
            continue
        if name in {"_cli", "_run_cli_with_package"}:
            tokens = tokens[1:]
        if name == "_list_issues":
            tokens = ["issue", "list", *tokens]

        start = 0
        while start < len(tokens):
            flag, equals, _ = (tokens[start] or "").partition("=")
            if flag not in global_flags:
                break
            audit.globals_seen.add(flag)
            start += 1
            if flag in VALUE_GLOBALS and not equals:
                start += 1

        # A command group can also be a complete path. Prefer the longest match.
        parts: list[str] = []
        path = ""
        for word in tokens[start:]:
            if word is None or word.startswith("-"):
                break
            parts.append(word)
            candidate = " ".join(parts)
            if candidate in flags:
                path = candidate
        if not path:
            audit.unresolved.append(f"{source.name}:{call.lineno}")
            continue

        audit.sites += 1
        audit.paths.add(path)
        for token in tokens[start + len(path.split()) :]:
            flag = (token or "").partition("=")[0]
            if flag in flags[path]:
                audit.pairs.add((path, flag))


def main() -> None:
    manifest = json.loads(
        (ROOT / "tests/fixtures/cli_surface_manifest.json").read_text(encoding="utf-8")
    )
    flags = manifest["flags_by_path"]
    globals_ = set(manifest["global_flags"])
    audit = Audit()
    for source in sorted((ROOT / "tests/integration").glob("test_*.py")):
        inspect_calls(source, flags, globals_, audit)

    print(
        f"Manifest: {len(flags)} paths, {sum(map(len, flags.values()))} path-flag pairs"
    )
    print(
        f"Invocation sites: {audit.sites}, paths: {len(audit.paths)}, literal pairs: {len(audit.pairs)}"
    )
    print(f"Global flags: {len(audit.globals_seen)}/{len(globals_)}")
    print("Unresolved calls:", ", ".join(audit.unresolved))
    print("Unverified paths:", ", ".join(sorted(set(flags) - audit.paths)))
    print("Pairs without literal evidence (check dynamic arguments separately):")
    for path, options in sorted(flags.items()):
        missing = sorted(flag for flag in options if (path, flag) not in audit.pairs)
        if missing:
            print(f"{path}: {', '.join(missing)}")


if __name__ == "__main__":
    main()
