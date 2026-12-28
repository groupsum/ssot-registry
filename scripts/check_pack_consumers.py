"""Run the four registered downstream compatibility suites against this workspace."""

import os
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

# Public GroupSum sources pinned for reproducible, credential-free CI.
PINS = {
    "cache-freshness-governance-pack": "1adc73f336f0b1f92cfd1059a1b076f8cf7141c2",
    "digital-signature-governance-pack": "93d2be794043350a39ad40e748bf02628f176997",
    "seo-aeo-aieo-governance-pack": "62f9cb566a586aa4a4e2739e6181baf92f7550bc",
    "url-query-attribution-foundations-governance-pack": "6f12684c3e89f45c288d4326b62447d578ea3255",
}


def verify(name: str, revision: str) -> None:
    with TemporaryDirectory() as tmp:
        url = f"https://codeload.github.com/groupsum/{name}/tar.gz/{revision}"
        with urlopen(url, timeout=60) as response, tarfile.open(fileobj=response, mode="r|gz") as archive:
            archive.extractall(tmp, filter="data")
        root = Path(tmp) / f"{name}-{revision}"
        scripts = sorted((root / "scripts").glob("*.py"))
        if not scripts:
            raise RuntimeError(f"No compatibility scripts in {name}")
        subprocess.run([sys.executable, "-m", "py_compile", *scripts], cwd=root, check=True)
        target = Path(tmp) / "installed"
        subprocess.run(
            ["uv", "pip", "install", "--no-deps", "--target", target, "."],
            cwd=root,
            check=True,
        )
        # Resolve SSOT from the active workspace, never a second registry from PyPI.
        env = dict(os.environ, PYTHONPATH=str(target), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=root, env=env, check=True)


if __name__ == "__main__":
    for package, commit in PINS.items():
        verify(package, commit)
