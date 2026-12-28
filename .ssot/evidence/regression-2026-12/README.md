# December 2026 regression evidence

The 46 receipts reference a common [corpus](corpus.json) by SHA-256.
The first observation is the [Linux linked run](https://github.com/groupsum/ssot-registry/actions/runs/52300968689)
on b695424b53d8c66ff58dbeaecc53715b80d44744. The corpus includes its manifest
and 43 relevant cases from monorepo-ssot-linked/linked-0.json. The interpreter
path is normalized to python. Shared execution IDs identify reused results.
The stdout summary contains the last line only.

For an independent regression pass on Windows with Python 3.12, run the
following from the checkout root in PowerShell.

```powershell
$proof = Get-Content -Raw .ssot/evidence/regression-2026-12/corpus.json | ConvertFrom-Json
$files = $proof.pytest[0].files
uv run --locked --all-packages python -m pytest --import-mode=importlib -q --junitxml=.venv/robustness.xml @files
uv run --locked python -m pytest -q tests/governance/test_index_rejections.py --junitxml=.venv/rejections.xml
uv run --locked --all-packages ssot validate .
uv run --locked --all-packages ssot registry sync-statuses . --dry-run
```

Compare test identities and results. The original JUnit hashes include volatile
timestamps and durations. The first run produced 180 passes and 518 passing
subtests. Graphviz was unavailable, so PNG export was skipped and supplies
no evidence here. The second run exercised three forbidden dependency edges.
A separate Windows linked run timed out on feature-parent-links at 180 seconds.
Its Linux producer completed in 94.60 seconds. The independent regression run
also exercised the parent-link suites.

T2 receipts identify their T1 sources and regression files. Consumer compatibility
uses the pinned downstream projects in scripts/check_pack_consumers.py.
The T3 receipt uses the certified 16-claim worker repair release for its live
guard. It also identifies the broader published release and frozen snapshot
for historical verification.
No release was issued to produce this evidence.
