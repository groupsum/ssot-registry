from pathlib import Path

from scripts.audit_cli_flag_coverage import Audit, inspect_calls


def test_literal_flags_are_scoped_to_the_longest_command(tmp_path: Path) -> None:
    source = tmp_path / "test_example.py"
    source.write_text(
        """
raise RuntimeError("test source must never execute")
run_cli("--registry", root, "graph", "export", "--format", "json", f"--output={dest}")
self._run_ok("--registry=demo", "graph", "export", "--output=file", "--open")
_cli(root, "graph", "lineage", "--help", "--open")
_run_cli_with_package(pkg, "graph", "lineage", dynamic_flag)
self._list_issues("--ids")
run_cli(*args)
""",
        encoding="utf-8",
    )
    flags = {
        "graph": ["--output"],
        "graph export": ["--format", "--output"],
        "graph lineage": ["--open"],
        "issue list": ["--ids"],
    }
    audit = Audit()
    inspect_calls(source, flags, {"--registry"}, audit)
    assert audit.sites == 4
    assert audit.paths == {"graph export", "graph lineage", "issue list"}
    assert audit.globals_seen == {"--registry"}
    assert audit.pairs == {
        ("graph export", "--format"),
        ("graph export", "--output"),
        ("issue list", "--ids"),
    }
    assert audit.unresolved == ["test_example.py:8"]


def test_dynamic_arguments_do_not_receive_automatic_credit(tmp_path: Path) -> None:
    source = tmp_path / "test_dynamic.py"
    source.write_text(
        'run_cli("profile", "create", flag)\n_cli(root, "init", *extra)\n',
        encoding="utf-8",
    )
    flags = {
        "profile create": ["--allow-feature-override-tier"],
        "init": ["--docs-mode"],
    }
    audit = Audit()
    inspect_calls(source, flags, set(), audit)
    assert audit.paths == set(flags)
    assert not audit.pairs
