---
name: ssot-registry-upgrade
description: Migrate a standalone SSOT registry, one workspace registry, the entire workspace, or only its inventory. Use for schema upgrades, interrupted batch recovery, and post-migration validation of retained proofs.
---

# SSOT Registry Upgrade

Run `ssot --version` on the executable you will use for migration and validation. Check the relevant command help if workspace support is uncertain. Use the execution setup in `$ssot-cli` if the installed executable is unavailable or stale. Keep the same runtime and target when resuming a batch.

## Choose the migration target

| User intent | Command | Effect |
| --- | --- | --- |
| Standalone registry | `ssot upgrade . --write-report` | Migrates the selected registry and refreshes packaged schemas. |
| Inventory only | `ssot workspace upgrade --dry-run`, then `ssot workspace upgrade` | Previews and applies the inventory format migration from 1 to 2 when needed. |
| Workspace root registry | `ssot --registry root upgrade --write-report` | Migrates the root registry and refreshes its schemas. |
| One child | `ssot --registry repo:api upgrade --write-report` | Migrates the selected child and refreshes its schemas. |
| Root, children, and inventory | `ssot --all-registries upgrade --dry-run`, then `ssot --all-registries upgrade --write-report` | Preflights all members, commits root and then children, and advances the inventory format after member commits. |

Registry schema versions and the workspace inventory format version independently. Use `--workspace PATH` before the command to locate an explicit workspace. If a batch is interrupted, rerun the same apply command with the same runtime. Use its per-registry results to diagnose blockers. Complete pending document sync or migration through its original operation before starting a conflicting workspace mutation.

The standalone workflow can use `upgrade . --sync-docs --write-report` when the operator intends to refresh managed templates. Run workspace managed-document sync separately through `$ssot-workspace`. A schema upgrade preserves the chosen catalog revisions.

## Verify and report

- Run `ssot validate . --write-report` for a standalone registry, or `ssot --registry root validate --write-report` or `ssot --registry repo:api validate --write-report` for one owner.
- Run `ssot --all-registries validate --write-report` after a workspace upgrade. The aggregate report includes member results and cross-registry reference errors.
- Verify relevant historical releases in their owning registry. For example, run `ssot --registry repo:api release verify-local --release-id rel:0.1.0 --blocking --no-write-artifacts` for an existing certified release. Preserve frozen snapshots and immutable catalog or release objects byte for byte.
- If migration reports malformed JSON or stale metadata, inspect the specific path and use a supported CLI repair. Avoid recursively reserializing `.ssot` or rewriting hashed history. Report the proof or document ID if a frozen input cannot be recovered and verified.
- Report the runtime version, inventory format delta, registry schema deltas, and the upgrade and validation report paths returned by the CLI.

For a reported document metadata mismatch, check the document schema version, the SPEC's linked ADR IDs, and the recorded content hash. Refresh authored document metadata in its owner and route a managed-catalog mismatch through the verified upstream source. For an implemented or partially implemented out-of-bounds feature, use `feature plan` to record the disposition that matches the operator's intent. A tolerated feature needs a lifecycle note. A prohibited implementation targets removal and needs release-blocking issue or risk linkage while the implementation remains present.
