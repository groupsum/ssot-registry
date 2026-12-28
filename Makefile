.PHONY: test test-core test-package test-all-supported-pythons lint build-package build-all release-metadata

PACKAGE ?= ssot-registry

test: test-core

test-core:
	python -m pytest --import-mode=importlib

test-package:
	uv sync --python 3.12 --package $(PACKAGE)
	uv run --python 3.12 --package $(PACKAGE) --no-sync python -m pytest --import-mode=importlib

test-all-supported-pythons:
	bash scripts/test_all_supported_pythons.sh

lint:
	uv run --locked ruff check tests pkgs
	uv run --locked ty check --error-on-warning

build-package:
	uv build --package $(PACKAGE)

build-all:
	uv build --all-packages
	pnpm build

release-metadata:
	python scripts/release_metadata.py show
