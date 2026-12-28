#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
target="${1:-ssot-registry}"
package=$(uv run --locked python - "$target" <<'PY'
import sys
import tomllib
from pathlib import Path

index = tomllib.loads(Path("index.toml").read_text())
target = sys.argv[1]
matches = [p["name"] for p in index["packages"] if p["ecosystem"] == "pypi" and
           (target in (p["id"], p["name"]) or Path(target).resolve() == Path(p["path"]).resolve())]
if len(matches) != 1:
    raise SystemExit(f"Unknown or ambiguous Python package: {target}")
print(matches[0])
PY
)
uv build --package "$package"
