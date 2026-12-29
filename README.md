# SSOT Registry

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/groupsum/ssot-registry"><img src="https://raw.githubusercontent.com/groupsum/ssot-registry/master/docs/assets/project-logo.svg" alt="SSOT Registry — linked requirements, tests and evidence" width="300"></a></p>
<p align="center"><strong>SSOT Registry</strong></p>
<p align="center">Trace each requirement through its tests to the evidence behind a release.</p>
<p align="center">
<a href="https://github.com/groupsum/ssot-registry/blob/master/pyproject.toml"><img alt="Workspace: uv" src="https://img.shields.io/static/v1?label=Workspace&amp;message=uv&amp;labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292F34&amp;color=008D65"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#packages">Packages</a> · <a href="#development-setup">Development Setup</a> · <a href="#validation">Validation</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license-and-attribution">License and Attribution</a></p>
<!-- readme-standards:end branding -->

---

## Overview

Track requirements from their source documents through tests, evidence and release decisions. Install the CLI with `uv tool install ssot-registry`, then run `ssot-registry --help`. See the [operator guide](GUIDE.md) for commands, screenshots and examples.

---

## Packages

<!-- readme-standards:begin workspace.members -->
| Member | Purpose | README | Registry |
| --- | --- | --- | --- |
| ssot-contracts | Canonical schemas, templates, manifests, and generated Python contract artifacts for SSOT. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/000-contracts/ssot-contracts/README.md) | [pypi](https://pypi.org/project/ssot-contracts/) |
| ssot-pack-contracts | Shared governance-pack metadata, manifest, and packaged document contracts for SSOT. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/000-contracts/ssot-pack-contracts/README.md) | [pypi](https://pypi.org/project/ssot-pack-contracts/) |
| ssot-codegen | Generators for SSOT contract, CLI, and TUI artifacts. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/020-codegen/ssot-codegen/README.md) | [pypi](https://pypi.org/project/ssot-codegen/) |
| ssot-core | Core Python runtime, registry model, validation, and release workflow APIs for SSOT. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/030-core/ssot-core/README.md) | [pypi](https://pypi.org/project/ssot-core/) |
| ssot-views | Derived projections, reports, and graph exports for SSOT. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/035-views/ssot-views/README.md) | [pypi](https://pypi.org/project/ssot-views/) |
| ssot-conformance | Reusable SSOT conformance harness, pytest plugin, and scaffold helpers. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md) | [pypi](https://pypi.org/project/ssot-conformance/) |
| ssot-cli | Primary CLI distribution for ssot-registry. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/050-cli/ssot-cli/README.md) | [pypi](https://pypi.org/project/ssot-cli/) |
| ssot-mcp | MCP server for optional SSOT pull-worker control-plane coordination. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/060-integrations/ssot-mcp/README.md) | [pypi](https://pypi.org/project/ssot-mcp/) |
| ssot-tui | Terminal UI package for ssot-registry workflows. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/060-integrations/ssot-tui/README.md) | [pypi](https://pypi.org/project/ssot-tui/) |
| ssot-registry | Umbrella distribution for SSOT that installs the core runtime and primary CLI together. | [README](https://github.com/groupsum/ssot-registry/blob/master/pkgs/070-facade/ssot-registry/README.md) | [pypi](https://pypi.org/project/ssot-registry/) |
<!-- readme-standards:end workspace.members -->

The [package index](index.toml) places both view packages in `035-views`, after `030-core`. Core builds the graph and reports. `ssot-views` exposes those builders for Python callers. The second view package is the [React lineage viewer](pkgs/035-views/ssot-lineage-graph/README.md). Its standalone build ships with ssot-core for offline use.

---

## Development Setup

To run one test after cloning, use Python 3.12 and uv. Choose one block and run it from the repository root. The first command installs all workspace packages and extras from the lockfile. The second reuses that environment.

**PowerShell**

```powershell
uv sync --locked --all-packages --all-extras
uv run --package ssot-registry --no-sync pytest --import-mode=importlib -v `
  pkgs/070-facade/ssot-registry/tests/test_ssot_registry.py::test_public_import
```

**POSIX shell**

```sh
uv sync --locked --all-packages --all-extras
uv run --package ssot-registry --no-sync pytest --import-mode=importlib -v \
  pkgs/070-facade/ssot-registry/tests/test_ssot_registry.py::test_public_import
```

Look for `test_ssot_registry.py::test_public_import PASSED` and `1 passed`. This checks that the public package imports. See [Validation](#validation) for the full suite.

For the JavaScript workspace, use Node 24 and pnpm 10.28.0 and run `pnpm install --frozen-lockfile`.

---

## Validation

Run `uv run --locked pytest --import-mode=importlib`, `pnpm test` and `uv run --locked readme-standards check --all`. Check the registry with `uv run --locked ssot-registry validate .`.

---

## Contributing

Add tests in the owning package. Keep integration cases in the root tests directory. Include the native locks and index in changes to package dependencies.

---

## Governance

The [GroupSum standard](https://github.com/groupsum/.monorepo-governance/blob/01e42eb15a86653d06bfdc945ba2b29ed127fe95/proposed-monorepo-standard.md) governs the [workspace profile](.github/monorepo.toml). Run `monorepo-governance check --native-index` after syncing both workspaces. See [governed releases](docs/governance-release.md) for the release and evidence requirements.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/groupsum/ssot-registry/blob/master/LICENSE).
<!-- readme-standards:end license -->

[Apache License 2.0](LICENSE)

### Notices

<!-- readme-standards:begin notices -->
No separate NOTICE file is declared. Review the license and bundled third-party attributions.
<!-- readme-standards:end notices -->

See the license for attribution requirements.
