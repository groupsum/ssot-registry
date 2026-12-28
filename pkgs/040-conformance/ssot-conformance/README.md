# ssot-conformance

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/groupsum/ssot-registry"><img src="https://raw.githubusercontent.com/groupsum/ssot-registry/master/docs/assets/project-logo.svg" alt="SSOT Registry — linked requirements, tests and evidence" width="300"></a></p>
<p align="center"><strong>ssot-conformance</strong></p>
<p align="center">Reusable SSOT conformance harness, pytest plugin, and scaffold helpers.</p>
<p align="center">
<a href="https://pypi.org/project/ssot-conformance/"><img alt="pypi: ssot-conformance" src="https://img.shields.io/pypi/v/ssot-conformance?labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/pyproject.toml"><img alt="Source version: 0.3.1" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.3.1&amp;labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/pyproject.toml"><img alt="Python: &gt;=3.11,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.11%2C%3C3.16&amp;labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/pyproject.toml"><img alt="Layer: 040-conformance" src="https://img.shields.io/static/v1?label=Layer&amp;message=040-conformance&amp;labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md#lifecycle-and-migration"><img alt="Lifecycle: active" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=active&amp;labelColor=292F34&amp;color=24654A"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292F34&amp;color=008D65"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md#notices"><img alt="Notice: not required" src="https://img.shields.io/static/v1?label=Notice&amp;message=not%20required&amp;labelColor=292F34&amp;color=5F584F"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/ssot-conformance/"><img alt="Monthly PyPI downloads: ssot-conformance" src="https://img.shields.io/pypi/dm/ssot-conformance?labelColor=292F34&amp;color=08704E"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md"><img alt="README hits: ssot-conformance" src="https://hits.sh/github.com/groupsum/ssot-registry/pkgs/040-conformance/ssot-conformance/README.md.svg?label=README%20hits&amp;labelColor=292F34&amp;color=08704E"></a>
</p>
<p align="center">
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md"><img alt="README standards: Package guide" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=Package%20guide&amp;labelColor=292F34&amp;color=67437E"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/tests/test_ssot_conformance.py"><img alt="Tests: Tests" src="https://img.shields.io/static/v1?label=Tests&amp;message=Tests&amp;labelColor=292F34&amp;color=67437E"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/README.md"><img alt="Certification: not certified" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20certified&amp;labelColor=292F34&amp;color=805500"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/.github/monorepo.toml"><img alt="Governance: Repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=Repository%20policy&amp;labelColor=292F34&amp;color=67437E"></a>
<a href="https://github.com/groupsum/ssot-registry/blob/master/.github/workflows/ci.yml"><img alt="Evidence: Verification runs" src="https://img.shields.io/static/v1?label=Evidence&amp;message=Verification%20runs&amp;labelColor=292F34&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

Reusable SSOT conformance harness, pytest plugin, and scaffold helpers.

### Why This Package

The separate distribution lets consumers install this package independently.

### When to Use

See the [detailed ssot-conformance guide](https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/GUIDE.md) for examples and supported operations.

### Features

The quick start verifies the `ssot_conformance` import. The usage example reports the installed ssot-conformance version.

### Non-Goals

Application commands and service integrations are outside the starter package scope.

---

## Getting Started

### Prerequisites

Use Python `>=3.11,<3.16`.

### Installation

#### Install with uv

<!-- readme-standards:begin installation.uv -->
```bash
uv add ssot-conformance
```
<!-- readme-standards:end installation.uv -->

#### Install with pip

<!-- readme-standards:begin installation.pip -->
```bash
python -m pip install ssot-conformance
```
<!-- readme-standards:end installation.pip -->

#### Install with Poetry

<!-- readme-standards:begin installation.poetry -->
```bash
poetry add ssot-conformance
```
<!-- readme-standards:end installation.poetry -->

### Quick Start

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [examples/quick_start.py](https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/examples/quick_start.py).

```python
import ssot_conformance

print(ssot_conformance.__name__)
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The interpreter prints `ssot_conformance`.

---

## Usage

### Common Workflows

<!-- readme-standards:begin example.usage -->
Source: [examples/usage.py](https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/examples/usage.py).

```python
from importlib.metadata import version

print(version("ssot-conformance"))
```
<!-- readme-standards:end example.usage -->

### Configuration

Use a virtual environment to isolate the installed version.

### Error Handling

If the import fails, check that the package is installed in the active interpreter.

### Best Practices

Import from the package's public module to avoid coupling callers to implementation details.

---

## Package Boundary

### What It Owns

The `ssot-conformance` maintainers own the distribution metadata, installed examples and tests in this directory.

### Public API and Import Surfaces

Import the package with `import ssot_conformance`.

### Entry Points

<!-- readme-standards:begin entry-points -->
- `pytest11` → `ssot-conformance` → `ssot_conformance.plugin`
<!-- readme-standards:end entry-points -->

### Injected Dependencies

Install the distribution with its declared dependencies.

### Protocol Consumers

Python consumers load the module through the standard import system.

### Extensions

Add functionality to the package source and exercise the public interface in package-owned tests.

---

## Operations and Readiness

### Operational Requirements

Install the distribution into the interpreter that will import it.

### Health and Observability

The package import is the initial smoke check.

### Security and Resource Limits

Run verification against a disposable workspace before changing a live registry.

### Compatibility

The Python requirement lives in the package manifest.

---

## Verification

### Tests

Run the package-owned tests against the installed distribution.

### Certification Status

Certification begins when release proof has been collected in the workspace registry.

### Evidence

The package test demonstrates the public import when the suite is run.

---

## FAQ

### Why

The member layout gives the package its own version, dependencies, and tests.

### How

Synchronize the workspace with `uv sync --locked --package ssot-conformance` to develop this member.

### When

Run the package tests when you change its source or distribution metadata.

---

## Documentation and Related Packages

### More Documentation

See the [workspace guide](../../../README.md) for repository-level commands.

### Related Packages

See the [workspace index](../../../index.toml) for other package members.

### Project Links

<!-- readme-standards:begin project-links -->
- [Discord](https://discord.gg/mAjzxwSwRp)
- [Homepage](https://github.com/groupsum/ssot-registry/tree/master/pkgs/040-conformance/ssot-conformance)
- [Issues](https://github.com/groupsum/ssot-registry/issues)
- [Repository](https://github.com/groupsum/ssot-registry/tree/master/pkgs/040-conformance/ssot-conformance)
- [pypi: ssot-conformance](https://pypi.org/project/ssot-conformance/)
<!-- readme-standards:end project-links -->

---

## Contributing

### How to Contribute

Open a pull request with changes and package-owned tests.

### Development Setup

Synchronize the locked workspace and run the package tests.

### Notes for Maintainers

Keep distribution metadata and installed examples current as the public interface evolves.

---

## Governance

### Ownership and Decision Making

The repository Code Owners review decisions about the package.

### Standards and Policies

The package follows the repository governance profile and package-guide policy.

### Lifecycle and Migration

Record public interface changes and migration instructions here as the package evolves.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/groupsum/ssot-registry/blob/master/pkgs/040-conformance/ssot-conformance/LICENSE).
<!-- readme-standards:end license -->

### Notices

<!-- readme-standards:begin notices -->
No separate NOTICE file is declared. Review the license and bundled third-party attributions.
<!-- readme-standards:end notices -->
