# Working in ssot-registry

- Use the root README for setup and package documentation. The workspace profile is in `.github/monorepo.toml`.
- Keep independently installable packages in `pkgs/<numbered-layer>/<package>`. Update `index.toml` and the affected native manifests and locks together when membership or dependencies change.
- Keep package tests with their owners and repository-level tests in `tests/`. Use shared workflow callers for CI and update the workflow pin and `actions-revision` together.
- Use the locked SSOT CLI to change registry records and preserve links to tests and evidence.

## Validate changes

Run from the workspace root with Python 3.12 and uv with workspace metadata support.

```sh
uv lock --check
uv sync --locked --all-packages
uv run --locked index-toml --file index.toml validate
uv run --locked readme-standards check --root . --all
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ty check
uv run --locked ssot validate .
uv run --locked ssot test run . --id 'tst:cert.104'
```

Run the native checks when touching those members.

```sh
pnpm install --frozen-lockfile
pnpm test
```

If the governance CLI is available, run `monorepo-governance --root . check --native-index` after syncing the workspace.
