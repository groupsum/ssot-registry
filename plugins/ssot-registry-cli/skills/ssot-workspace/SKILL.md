---
name: ssot-workspace
description: Set up and operate a monorepo with multiple SSOT registries. Use for workspace inventory and membership, registry selection across packages, and shared or local managed ADR/SPEC catalogs and bulk sync.
---

# SSOT Workspace

Use a verified SSOT CLI that supports `workspace` and `docs`. Use the same executable for a workflow and its retries. A workspace inventory at `.ssot/workspace.json` maps stable registry IDs to paths relative to the workspace root. The root has its own registry and is also an inventory member.

## Select a target

| Intent | Example | Effect |
| --- | --- | --- |
| Nearest registry | From `services/api`, run `ssot validate` | Checks the nearest ancestor registry. |
| One enrolled child | `ssot --registry repo:api validate` | Checks the selected child. |
| Root registry | `ssot --registry root validate` | Checks the root's local rows and reference shape. Supported cross-registry targets are checked by aggregate validation. |
| Every enrolled registry | `ssot --all-registries validate --write-report` | Checks the root and children, resolves supported cross-registry references, and writes `.ssot/reports/workspace/validation.report.json`. |
| Inventory from another directory | `ssot --workspace ../platform workspace list` | Reads the specified inventory and lists its declared members. |

`--workspace PATH` accepts the workspace directory or its manifest. An explicit workspace anchors implicit registry targeting at that root. Place global flags before the command. Use a positional registry path or a registry selector. The aggregate selector supports `validate`, `registry export --format json`, `graph export --format json|dot`, `docs sync`, and `upgrade`. Boundary and release operations select one owner. Boundary membership defines proof scope. The CLI has no `--scope` flag.

## Initialize and enroll

Run from the intended workspace directory. Supply exact paths and stable IDs for each new registry.

```sh
ssot init . --repo-id repo:platform --repo-name Platform
ssot workspace init
ssot --registry root docs sync
ssot init services/api --repo-id repo:api --repo-name API
ssot workspace add --path services/api
ssot workspace show --id repo:api
```

The first two commands create the root registry and a root-only inventory. Root sync makes the verified built-in catalog available. Child init creates a registry at the exact path. `workspace add` enrolls it, and `workspace show` reports its declared path. Start at `workspace add` for an existing child. Use `workspace move --id ID --path PATH` to update an already relocated member's inventory path and `workspace remove --id ID` to unenroll an unreferenced child while keeping its files. Init requires an exact target and rejects registry selectors, including `--all-registries`.

The CLI writes an inventory with this shape after enrollment.

```json
{
  "schema_version": "2",
  "root_registry_id": "repo:platform",
  "registries": {"repo:platform": ".", "repo:api": "services/api"},
  "artifact_formats": {"catalog": "1", "proof": "1"}
}
```

## Sync managed ADRs and SPECs

New children default to **shared** and pin managed objects in the root catalog. `init ... --docs-mode local` stores verified copies of the same managed objects in the child so they can resolve offline. Each registry owns its authored ADRs and SPECs in either mode.

```sh
ssot --registry root docs sync
ssot --registry repo:api docs sync
ssot --all-registries docs sync --dry-run
ssot --all-registries docs sync
ssot --registry repo:api docs status
ssot --registry repo:api docs set-mode --mode local
ssot --registry repo:api docs set-mode --mode local --apply
```

- Root sync publishes the built-in catalog and leaves child locks at their current revisions. Child sync advances the selected child. Use `--catalog-digest SHA256` for a specific verified revision on one child. Use `--source PACK_ID` for a pack catalog already published through root `pack sync`.
- Bulk sync previews the whole plan with `--dry-run`. Apply preflights all members, commits root first, and updates children to one verified digest. Rerun the same apply command after interruption to resume the recorded revision. Resolve any reported member conflict or missing proof input before continuing.
- `docs status` reports the mode, active locks, and retained frozen inputs. `set-mode` previews by default. Apply verifies required historical objects before changing storage. Use `--mode shared` for the reverse conversion. Legacy children can adopt a lock when their current inputs and history can be verified.
- Validate after a change. For an existing release, use `ssot --registry repo:api release verify-local --release-id RELEASE_ID` to verify that its frozen inputs still resolve. Historical catalog and snapshot bytes must remain intact.

Use `$ssot-registry-upgrade` for inventory or registry schema migration and `$ssot-proof-chain-and-certification` for composed releases.
