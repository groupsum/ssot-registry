# SSOT workspaces for polyglot monorepos

**Proposed.** A workspace has one root registry and an explicit inventory of child registries. Each registry owns its authored documents, entities, configuration, lifecycle and evidence. New child registries share managed ADRs and SPECs from the root by default and can opt into local copies. The root can prove a cross-component release by pinning a declared set of child proofs. A component can participate without publishing a package.

The accepted CLI selectors are `--registry ID`, `--registry root`, and `--all-registries`. The default remains nearest-registry discovery. In this proposal, *root registry* means the workspace's own SSOT, and *whole workspace* includes that registry and every declared child.

## 1. Workspace manifest and identity

File at `<workspace>/.ssot/workspace.json`:

```json
{
  "schema_version": "2",
  "artifact_formats": {"catalog": "1", "proof": "1"},
  "root_registry_id": "repo:acme.platform",
  "registries": {
    "repo:acme.platform": ".",
    "repo:acme.identity": "services/identity",
    "repo:acme.client": "packages/client",
    "repo:acme.edge": "infra/edge"
  }
}
```

| Field | Contract |
| --- | --- |
| `schema_version` | Required string. The current workspace format is `"2"` and versions independently of the registry schema. The runtime also reads version `"1"`. |
| `artifact_formats` | Required in version 2. Records the supported catalog and proof writer formats, currently `"1"` for both. |
| `root_registry_id` | Required normalized registry ID. Its inventory entry must be `.`, and the root registry's `repo.id` must match it. Exactly one entry uses `.`. |
| `registries` | Required object mapping unique, normalized registry IDs to unique workspace-relative directories. Each directory contains `.ssot/registry.json` with the matching `repo.id`. Members can be nested at any depth. An inventory is explicit and does not scan for packages or discover child registries recursively. |

Reject duplicate JSON keys, repeated canonical paths, absolute paths, parent traversal, paths that resolve outside the workspace through symlinks or junctions, missing manifests, and unsupported schema versions where applicable. Resolve paths using host filesystem semantics while storing portable forward-slash relative paths. Workspace discovery uses the nearest ancestor manifest when required. A manifest for a nested independent workspace creates its own discovery boundary. Registering a child from inside another workspace's boundary is an error, including when revealed by full validation.

Registry identity comes from `repo.id`. A qualified entity reference is an object with `registry_id` and `entity_id`. A directory move changes the inventory path and leaves references intact. Existing local ID arrays keep resolving within the selected registry's effective view. Initial cross-registry links cover typed boundary and release dependencies and the managed document imports described below. The workspace graph adds edges for these relations. Arbitrary cross-registry entity relations can be specified separately.

## 2. CLI and selection

Syntax is `ssot [global flags] command [subcommand ...] [path] [operation flags]`. The existing executable aliases keep the same parser. The tables enumerate every global flag and every command, subcommand and flag introduced or changed by this proposal. The [current complete parser table](../pkgs/050-cli/ssot-cli/README.md#complete-parser-manifest) and its [machine-readable fixture](../tests/fixtures/cli_surface_manifest.json) enumerate existing commands and flags. The live parser governs any discrepancy.

### 2.1 Global flags

| Flag | Status | Input, default and effect |
| --- | --- | --- |
| `--help`, `-h` | Existing | Shows help and exits. Command and subcommand help remain available at their own levels. |
| `--version` | Existing | Prints installed SSOT package versions and exits. The local flag `init --version` still sets the initial registry version. |
| `--output-format FORMAT` | Existing | `json` (default), `yaml`, `toml`, `csv`, or `df`. Renders the command response using existing format rules. The workspace JSON envelope is the supported machine contract. |
| `--output-file PATH` | Existing | On normal command return, writes the rendered response to the specified path and still prints it to stdout. A report, evidence artifact, or export is a separate output. |
| `--workspace PATH` | New | Supplies an explicit workspace directory or its `.ssot/workspace.json` file. Before a manifest exists, use the directory form with `workspace init`. Provides workspace context for `workspace …`, `--registry`, `--all-registries`, or an exact-path child init. With an implicit registry target, it anchors nearest-registry resolution at the explicit workspace directory. |
| `--registry ID\|root` | New | Selects one entry from the workspace inventory. `root` is an alias for the ID in `root_registry_id`. A missing entry or selected registry mismatch fails before dispatch. |
| `--all-registries` | New | Selects root and every declared member for the explicit allowlist below. Starts with the declared inventory and reports invalid members individually. |

`--registry`, `--all-registries`, and a legacy target positional are mutually exclusive on registry-targeted commands. `--workspace` with a positional restricts resolution to that workspace. Commands without an SSOT target, such as package-manifest inspection, reject registry selectors. `workspace` subcommands operate on the workspace manifest and accept only workspace context, result flags, and their own leaf flags. There is no `--scope` flag.

| Input | Expected effect |
| --- | --- |
| Run `ssot validate` from `services/identity/internal/` | Selects the nearest registry, Identity, using existing ancestor discovery. |
| `ssot validate services/identity` | Uses the existing positional path. Registry-targeting paths keep their directory, `.ssot` directory and registry-file forms. |
| `ssot --registry repo:acme.identity validate` | Selects Identity, including when invoked from a sibling directory. |
| `ssot --registry root validate` | Checks the root registry's local rows and external-reference shape. Reports external targets as unchecked. |
| `ssot --all-registries validate` | Checks every member and resolves supported typed references. |
| `ssot --workspace ../platform --registry root validate` | Selects the explicitly named workspace's root from another directory. |
| `ssot --all-registries boundary freeze --boundary-id bnd:platform.auth` | Rejects the invocation before any write or test execution. |

Use a single resolved context for the registry file, registry directory, workspace membership, configuration, test working directories and default artifact paths. Preserve legacy single-registry commands outside any workspace. An explicit registered target never falls back to an ancestor. An exact creation path supplied to `init` remains an exact path.

### 2.2 Commands and command flags

| Top-level command | Status | Inputs and effect |
| --- | --- | --- |
| `workspace` | New | Dispatches inventory operations below. Has no command-local flags. |
| `docs` | New | Dispatches managed document operations. Has no command-local flags. Leaves use the same registry selectors as `validate` and `boundary`. |
| `validate [path]` | Existing, extended | Path selects one registry as today. Existing `--write-report` writes the result to the owning registry's `.ssot/reports/validation.report.json`. With `--all-registries`, validates inventory, local documents and cross-registry references and writes `.ssot/reports/workspace/validation.report.json` when requested. No test commands run. |
| `init [path]` | Existing, extended | `--repo-id ID`, `--repo-name NAME` and `--version VERSION` seed metadata (existing defaults `repo:example`, `example`, `0.1.0`). New `--docs-mode shared\|local` controls storage for a newly created workspace child. With no flag, such a child uses `shared`. Standalone and root targets keep their local layout. An existing workspace registry uses the storage conversion command. `--force` retains its existing standalone replacement behavior and is rejected when replacing an enrolled or lock-backed registry. Membership is added separately. |
| `upgrade [path]` | Existing, extended | Existing `--target-version`, `--sync-docs` and `--write-report`. A path or registry selector upgrades one registry and refreshes its packaged schemas. `--all-registries` upgrades the root, every child, and the workspace inventory. Add `--dry-run` to preview the batch. Batch upgrades and lock-backed children use a separate document sync step. |
| `registry`, `graph`, `boundary`, `release` | Existing, extended | Group commands. Flags belong to the leaf commands in the following tables. |
| `adr`, `spec`, `feature`, `profile`, `test`, `claim`, `evidence`, `issue`, `risk`, `config`, `conformance`, `pack`, `campaign`, `leases`, `maturity`, `repo-watch`, `worker` | Existing | Preserve each operation's flags and behavior. Registry-targeting leaves use the shared single-registry selector. Local pack, worker, conformance and automation state retain their existing ownership. |

The `--all-registries` allowlist includes `validate`, `registry export`, `graph export`, `docs sync`, and `upgrade`. Synchronization and upgrades apply root first. Lifecycle commands still target one owning registry. `feature list`, `graph lineage`, `release list`, `config show`, `test run` and `registry sync-statuses --dry-run` also take a single registry.

### 2.3 Workspace subcommands and subcommand flags

Manifest writes are atomic and locked. Inputs to `add` and `move` are workspace-relative member directories.

| Subcommand | Inputs and example | Output and effect |
| --- | --- | --- |
| `workspace init` | No leaf flags. `ssot --workspace . workspace init` | Reads the existing root registry and initializes a root-only manifest. Returns its path and root ID. When the existing built-in ADRs and SPECs match a verified source catalog, index that digest at bootstrap. Otherwise report that catalog sync is required before initializing a lock-backed child. An existing manifest is an error. Create the root first with `ssot init . --repo-id repo:acme.platform --repo-name Platform`. |
| `workspace list` | No leaf flags. `ssot workspace list` | Returns the manifest's rows in stable order, including ID, directory and root marker. Use `ssot --all-registries validate` to check member health. |
| `workspace show` | Required `--id ID`. `ssot workspace show --id repo:acme.identity` | Returns one entry, including its declared location and expected registry file. Unknown ID fails. |
| `workspace add` | Required `--path DIR`. `ssot workspace add --path services/identity` | Loads an existing registry at the exact path, validates its declared mode and imports, and derives its ID from `repo.id`. Adds one entry and returns it with the effective document mode. Legacy registries without mode metadata enter as `local`. This command writes the inventory only and never initializes, syncs, or converts the child. Duplicate ID, duplicate path or invalid member fails. |
| `workspace move` | Required `--id ID --path DIR`. `ssot workspace move --id repo:acme.identity --path services/auth` | Updates the inventory after files have been moved. The new path must contain the same `repo.id`. Returns old and new paths. The root entry is fixed. |
| `workspace remove` | Required `--id ID`. `ssot workspace remove --id repo:acme.edge` | Removes the inventory entry and returns it. Keeps files and evidence in place. Refuse to remove the root or a member referenced by another registry. This check requires readable registry metadata and includes retained release references. |
| `workspace upgrade` | Optional `--dry-run`. `ssot workspace upgrade` | Migrates inventory format 1 to format 2 and checks referenced catalog and certification formats. Keeps catalog and proof bytes intact. |

For a practical workspace result, `ssot --all-registries validate --write-report` returns `passed`, `root_registry_id`, the member results keyed by registry ID, tagged cross-registry errors, and `report_path`. Return exit 0 on success, 1 on registry, workspace, or guard failure, and 2 for CLI usage errors such as incompatible selectors. A missing child appears as a member error and does not suppress remaining member diagnostics. `ssot --registry root validate` can still inspect the root when an unrelated member directory is missing.

For example, with a missing child directory in the example workspace:

```json
{
  "passed": false,
  "root_registry_id": "repo:acme.platform",
  "registries": {
    "repo:acme.platform": {"passed": true},
    "repo:acme.identity": {"passed": true},
    "repo:acme.client": {"passed": true},
    "repo:acme.edge": {"passed": false, "code": "MISSING_REGISTRY"}
  },
  "reference_errors": [],
  "report_path": ".ssot/reports/workspace/validation.report.json"
}
```

### 2.4 Managed document subcommands and flags

| Subcommand | Inputs | Output and effect |
| --- | --- | --- |
| `docs status` | No leaf flags. Select one workspace registry. | At the root, returns current catalog digests by source. For a child, returns storage placement, locks, and missing proof objects, or reports legacy local layout. |
| `docs sync` | Optional `--source SOURCE` (defaults to `builtin` or takes an exact pack ID), `--catalog-digest SHA256` (one child only), and `--dry-run`. | Root built-in sync builds and publishes a complete ADR/SPEC catalog from the installed upstream source. Root pack publication uses existing `pack sync`. On a lock-backed child, advances one source lock to the current verified root revision or to the explicitly supplied digest. With `--all-registries`, preflights the complete plan, syncs the root first, and updates each child to the same digest. A local child copies verified objects before committing. `--dry-run` previews the same plan without writes. |
| `docs set-mode` | Required `--mode shared\|local`. Optional `--apply`. Select one child. | Previews moving active and retained proof objects to the requested storage location. `--apply` verifies and commits the storage change. An already matching lock-backed mode is a no-op. Applying `local` to a legacy child explicitly adopts the lock format while keeping local storage. |

An aggregate sync uses the root's proposed catalog revision to plan every child update. Built-in sync can publish that revision as the first write. Pack sync uses the root's already verified pack catalog and leaves pack acquisition and trust decisions in `pack sync`. The batch reports the target digest and each member's result. A dry run performs planning and checks without writing manifests, registry files, or catalog objects. A missing source, invalid member, or unresolved proof input fails the whole preflight before registry writes. See the batch commit and retry rules below.

### 2.5 Existing export and proof subcommands with workspace behavior

| Subcommand | Existing flags | New input or behavior |
| --- | --- | --- |
| `registry export` | Required `--format`, optional `--output PATH`. Single-registry formats remain `json\|csv\|df\|yaml\|toml`. | With `--all-registries`, require `--format json`. Export a versioned envelope with registry IDs, member paths and their individual documents. Default `.ssot/exports/workspace.registries.json`. |
| `graph export` | Required `--format`, optional `--output PATH`. Existing formats are `json\|dot\|png\|svg`. | Add whole-workspace `json` and `dot` initially. Nodes retain qualified IDs and owning registries. Add typed cross-registry edges. Default `.ssot/graphs/workspace.graph.<format>`. Fail a whole-workspace export on missing or invalid required input. |
| `boundary create`, `boundary update` | Create requires `--id` and `--title`; may take `--feature-ids` and `--profile-ids`. Both keep `--body`, `--body-file` and legacy state flags. Update takes `--id` and optional replacement metadata. | Root-only `--members-file PATH` sets or replaces the explicit child boundary set on a draft. An empty member array clears it on a draft. Once frozen, changed scope requires a new boundary. For composed boundaries, only `boundary freeze` establishes frozen state and only its verified snapshot satisfies a release gate. |
| `boundary freeze` | `--boundary-id ID`; defaults to active boundary in the selected registry. | Same command. Freezes exactly one boundary and returns its snapshot path and digest. If composed, resolve and pin already-frozen child boundaries before committing the root freeze. |
| `boundary run-tests` | `--id ID` (active boundary by default), `--dry-run`, `--evidence-output PATH`. | Same selection rules and output. Uses the selected registry's own test metadata and anchored working directory. Root execution covers root-owned tests. |
| `test run`, `claim evaluate`, `evidence verify`, `profile evaluate\|verify` | `test run` takes `--id` or `--ids`, `--dry-run`, `--evidence-output`; the others take their existing entity selectors. `claim evaluate` also supports `--include-tier-gate`. | Keep existing execution and output shapes. Claims cite actual linked evidence. Required skipped or unavailable tests block certification even if an execution summary has zero failures. |
| `registry sync-statuses` | `--dry-run`. | Computes and optionally applies status convergence within the selected registry. |
| `adr sync`, `spec sync` | Existing optional registry positional. | Keep kind-specific behavior on standalone and existing legacy children. On a workspace root or lock-backed child, use `docs sync` to advance a full built-in catalog revision. A legacy kind-specific root sync does not advance the pointer consumed by children. |
| `pack sync` | All existing pack inputs and preflight flags. | Existing behavior applies to standalone and legacy children. At a workspace root, successful materialization also makes a verified pack catalog revision available. Lock-backed children use `docs sync --source PACK_ID` for document updates and retain pack inspection and preflight. |
| `release create`, `release update` | Create requires `--id`, `--version`, `--boundary-id`; can also take `--boundary-ids`, `--claim-ids`, `--evidence-ids`. Both retain existing version, status, boundary and body inputs where supported today. | Root-only `--inputs-file PATH` sets or replaces the planned child proofs and optional delivery requirements. Accept replacement only before certification. A composed release enters as draft or candidate and advances through the gated operations. Existing local claim, evidence and boundary edits still target one owner. |
| `release certify` | `--release-id ID` (active release by default), `--write-report`. | New `--proof-context-file PATH` supplies provenance for an exportable certification bundle. Required for a composed release and for a child certification used as a workspace proof input. Standalone certification without it remains supported. |
| `release promote`, `release publish` | `--release-id ID` (active release by default). | New `--receipts-file PATH` supplies verifiable external delivery receipts for the current gate. Required when the release declares delivery requirements for that gate. Returns the snapshot and verified receipt summary. No publisher or deployment command is called. |
| `release verify-local` | `--release-id`, `--path-policy ssot-only\|declared\|full-repo`, `--no-write-artifacts`, `--blocking`. | Existing selected-registry assurance operation. For a composed release, also check pinned proof integrity and dependency validity. A full-repo source snapshot follows its existing path policy, independently of registry selection. |
| `release revoke` | Required `--release-id ID --reason TEXT`. | Existing state change and revocation snapshot. Workspace validation reports dependent releases as affected and future gates fail against the revoked dependency. It leaves their historical snapshots available and records the dependent release's current state. |

There are no changes to the signatures of `boundary get\|list\|delete\|add-feature\|remove-feature\|add-profile\|remove-profile` or `release get\|list\|delete\|add-boundary\|remove-boundary\|add-claim\|remove-claim\|add-evidence\|remove-evidence`. Enforce composed-boundary scope immutability and composed-release transition rules in core on every write path, including CRUD and repair callers. The existing `feature certify-proof-graph` convenience command keeps its current single-registry workflow. Composed releases use the explicit stages below.

## 3. Proof inputs and lifecycle

### 3.1 Define and freeze a coordinated boundary

For `--members-file scope.json`, use a JSON object with required `members`. Every row has `registry_id` and `boundary_id`. Each pair is unique and refers to a child in the same workspace. The first release supports one composition level. A child can be located at any filesystem depth.

```json
{
  "members": [
    {"registry_id": "repo:acme.identity", "boundary_id": "bnd:identity.tokens"},
    {"registry_id": "repo:acme.client", "boundary_id": "bnd:client.auth"}
  ]
}
```

```powershell
ssot --registry repo:acme.identity boundary freeze --boundary-id bnd:identity.tokens
ssot --registry repo:acme.client boundary freeze --boundary-id bnd:client.auth
ssot --registry root boundary create --id bnd:platform.auth --title "Platform auth" --feature-ids feat:platform.auth-interop --members-file scope.json
ssot --registry root boundary freeze --boundary-id bnd:platform.auth
```

Each child freeze writes a child snapshot. The root freeze writes one root snapshot that pins each qualified child boundary and its immutable snapshot digest. Digest a versioned canonical scope representation with stable ordering and no absolute checkout paths. If a child is still draft or its frozen snapshot is missing or inconsistent, fail before changing the root. Edge remains a workspace member and can release independently. The freeze locks intended scope. Implementation and tests can follow.

### 3.2 Run and collect proof

Run native component checks in the component that owns them. For example, `ssot --registry repo:acme.identity boundary run-tests --id bnd:identity.tokens --evidence-output identity-tests.json` runs selected test rows with their registered command, arguments, environment, working directory and expected result. The root runs interoperability checks against declared component revisions or artifact digests. Existing test execution outputs can be linked into evidence rows. Use status synchronization, claim evaluation and evidence verification to close the proof chain before certification.

`--proof-context-file` is a JSON object with required `source_revision`, and arrays `artifacts` and `tested_components`. A source revision identifies the exact immutable source snapshot, such as a Git commit. Each artifact gives a release-local `artifact_id`, `digest` and optional `locator`. Empty `artifacts` supports source-only work. Each tested component gives `registry_id`, `release_id`, `source_revision` and the `artifact_digests` actually exercised by the integration evidence. An independent child uses an empty `tested_components` array. The certification bundle includes the qualified release ID, frozen boundary snapshot digests, verified claim/evidence inventory, provenance, and its own content digest.

Example child context in `client-proof.json`:

```json
{
  "source_revision": "<immutable Client source revision>",
  "artifacts": [
    {
      "artifact_id": "client-package",
      "digest": "sha256:<Client artifact digest>"
    }
  ],
  "tested_components": []
}
```

The root's `platform-proof.json` carries the root source revision and a tested entry for each distinct selected child release. A tested entry's artifact digests may be empty for a source-only component. To certify, core verifies that the claimed values match the provenance recorded in the linked, verified interoperability evidence, such as a CI test artifact containing the check's inputs. Merely submitting a proof context cannot establish that a particular build was tested.

### 3.3 Assemble and certify a release

`--inputs-file` is a JSON object with required `components` and optional `delivery_requirements`. A component row has `registry_id`, `boundary_id`, `release_id`, `source_revision`, and `certification_digest`. The matching certification bundle must exist in the selected child registry's immutable proof store. The root must supply one entry per frozen child boundary. Source revisions and digests in the following example are illustrative and must be supplied by the producing jobs.

```json
{
  "components": [
    {
      "registry_id": "repo:acme.identity",
      "boundary_id": "bnd:identity.tokens",
      "release_id": "rel:identity.2.4",
      "source_revision": "<immutable source revision>",
      "certification_digest": "sha256:<certification bundle digest>"
    },
    {
      "registry_id": "repo:acme.client",
      "boundary_id": "bnd:client.auth",
      "release_id": "rel:client.5.1",
      "source_revision": "<immutable source revision>",
      "certification_digest": "sha256:<certification bundle digest>"
    }
  ],
  "delivery_requirements": [
    {
      "phase": "publish",
      "registry_id": "repo:acme.client",
      "artifact_id": "client-package",
      "destination": "npm:acme-client",
      "issuer": "acme-release-ci"
    }
  ]
}
```

```powershell
ssot --registry repo:acme.identity release certify --release-id rel:identity.2.4 --proof-context-file identity-proof.json --write-report
ssot --registry repo:acme.client release certify --release-id rel:client.5.1 --proof-context-file client-proof.json --write-report
ssot --registry root release create --id rel:platform.2026.12 --version 2026.12 --status candidate --boundary-id bnd:platform.auth --claim-ids clm:platform.auth-interop --evidence-ids evd:platform.auth-interop --inputs-file release-inputs.json
ssot --registry root release certify --release-id rel:platform.2026.12 --proof-context-file platform-proof.json --write-report
```

Given passing local gates, certification checks exact child snapshot and proof digests, required release stages, current revocation state, source/artifact alignment with verified integration evidence, and full coverage of the frozen scope. Existing local guard checks for claim tier, required evidence and release-blocking issues and risks still apply. The root certifies its own release and local claims. Each child stage changes only through a child-owned command. Missing or mismatched inputs leave the candidate unchanged and return the failing qualified dependency.

### 3.4 Promote, publish and revoke

A delivery requirement declares `phase` (`promote` or `publish`), `registry_id`, `artifact_id`, `destination`, and trusted `issuer`. `--receipts-file` contains an array of independently verifiable receipt envelopes. Each identifies the phase, owning release, artifact ID and digest, destination, outcome, immutable receipt/evidence locator and issuer. Trust configuration maps issuer IDs to verification keys. Begin with a documented signed, distribution-neutral envelope. CI supplies authenticated receipts and retains the source delivery record. Output may summarize receipts without echoing runner credentials or raw transport logs.

Illustrative decoded input for `publication-receipts.json`. The signature covers the complete versioned payload, including the coordinated release, so a receipt for one release cannot silently authorize a different release.

```json
[
  {
    "payload": {
      "schema_version": "1",
      "phase": "publish",
      "root_release": {
        "registry_id": "repo:acme.platform",
        "release_id": "rel:platform.2026.12"
      },
      "artifact_release": {
        "registry_id": "repo:acme.client",
        "release_id": "rel:client.5.1"
      },
      "artifact_id": "client-package",
      "artifact_digest": "sha256:<Client artifact digest>",
      "destination": "npm:acme-client",
      "outcome": "succeeded",
      "receipt_locator": "<immutable CI delivery record>",
      "issuer": "acme-release-ci"
    },
    "signature": "<signature of canonical payload bytes>"
  }
]
```

```powershell
ssot --registry root release promote --release-id rel:platform.2026.12
ssot --registry root release publish --release-id rel:platform.2026.12 --receipts-file publication-receipts.json
```

For the example, promotion uses the certified proof and requires no delivery receipts. Publishing requires a successful trusted receipt for the pinned Client package digest. An image, documentation deploy, or source-based infrastructure change could declare its own destination and proof. If one of several external jobs fails, preserve successful receipts and retry unfinished work in CI. Until all required receipts verify, the root remains at its prior stage. SSOT publication is the local proof record and its published snapshot.

Freeze, certification, promotion and publication should prepare content-addressed artifacts before the locked registry commit. Identical retries return the recorded result. Changed inputs after the applicable stage fail with guidance to create a new boundary or candidate. Serialize writers per owning registry. At a transition, hold the owner and referenced-member locks in stable registry-ID order while rechecking child state and committing the owner update. This protects against concurrent revocation without cross-registry writes. Revocation flags affected dependents and blocks subsequent gates. External rollback belongs to its delivery system.

## 4. Managed ADR and SPEC modes

### 4.1 One lock format and two storage locations

A lock-backed child stores one managed document binding per child-visible ID. Each binding identifies its source catalog entry. The child stores a source lock for each installed catalog. A source lock identifies an immutable, digest-addressed catalog manifest. The manifest binds source authority and release to the full ADR/SPEC inventory, dependency edges, and document payload digests. Source versions remain useful metadata. The manifest digest determines exactly which bytes a child uses.

| Mode | Allowed store for managed objects |
| --- | --- |
| `shared` | The workspace root's content-addressed store, located by `catalog_registry_id` in the workspace inventory. This is the default for new workspace children. |
| `local` | The child's content-addressed store. It contains a verified copy of the catalog manifests and document objects needed by the child and its retained proofs. The child's managed document resolver works with the root unavailable. |

The mode is a storage selector. Both locations hold the same object format and use the same resolver and digest checks. Persist the mode and lock together in the owning registry so the registry commit changes both atomically. For a newly created lock-backed child, managed docs are read-only in both modes. An authored ADR or SPEC stays in the child's existing document rows and files. The effective document index resolves authored rows and managed bindings for existing local ID lists, without inventing files or rewriting IDs. The workspace root and legacy local registries continue their current document layout. At a workspace root, verified sync results also populate the content-addressed store.

Example fragment in Identity's `repo` metadata. Switching to local storage changes `mode` and leaves `source_locks` and the catalog-backed ADR and SPEC rows intact. Each managed row cites its source in `catalog_source`. Its bytes are addressed by `content_sha256`.

```json
{
  "managed_docs": {
    "mode": "shared",
    "catalog_registry_id": "repo:acme.platform",
    "source_locks": {
      "pack:acme.policy": "sha256:<catalog manifest digest>"
    }
  }
}
```

Define the managed object bytes explicitly and version the encoding. The same document blob key must verify byte for byte in both locations. Hash existing rendered files separately when checking legacy content. A local render hash cannot substitute for a canonical source digest. The catalog pointer for a source can advance, while the catalog manifest and objects are immutable. Store the objects and manifest first, verify all dependencies, then atomically advance the pointer. Two releases publishing the same bytes can reuse the blob; conflicting catalogs that claim the same authority and source revision are a validation error.

Single-registry validation checks that child's effective index from its selected store. It fails with the missing or mismatched digest if a locked object is unavailable. Whole-workspace validation reports consumers and materializations per managed revision. Author-determined IDs, titles and coincidentally identical content do not merge local documents. An authored-ID collision blocks a lock update. Registry export preserves bindings and provenance, and graph export identifies the source catalog and consumer. Tests, claims and evidence keep their existing ownership.

### 4.2 Initialize, enroll, and sync

Initialization creates a registry at an exact directory. A registry ID selector resolves an existing inventory entry, so creation uses a path. Document sync operates on registries that already exist and uses the registry selectors.

| Target | Initialize | Sync upstream managed documents |
| --- | --- | --- |
| Workspace root | `ssot init . --repo-id repo:acme.platform --repo-name Platform` creates the registry. `ssot --workspace . workspace init` creates the inventory and enrolls the root. | `ssot --registry root docs sync` ingests built-in upstream ADRs and SPECs once and publishes the verified catalog revision at the root. Root pack sync publishes pack catalogs. Child locks stay at their selected revisions. |
| One child | `ssot init services/identity --repo-id repo:acme.identity --repo-name Identity` creates a shared child and pins the current root built-in catalog. Add `--docs-mode local` to copy that same catalog into the child. `ssot workspace add --path services/identity` enrolls the child. | `ssot --registry repo:acme.identity docs sync` updates Identity's built-in catalog lock. It reads the already published root revision. Shared mode updates the lock. Local mode also copies verified objects to Identity. |
| Entire workspace | `ssot --all-registries init` is rejected before writes. The inventory lists existing registries, and each new child has an explicit path and ID. | `ssot --all-registries docs sync` syncs the root first, then updates every registered child to that exact root catalog revision. Add `--dry-run` to preview the same operation. |

An existing root starts with `workspace init`. An existing child starts with `workspace add`. An exact child path selects the nearest manifest above it. Use `--workspace PATH` to supply the workspace explicitly. `init` rejects `--registry root` and named registry selectors because those refer to existing inventory entries. For another directory, pass it as the exact positional target, such as `ssot init ../platform --repo-id repo:acme.platform`.

```powershell
ssot init services/identity --repo-id repo:acme.identity --repo-name Identity
ssot workspace add --path services/identity
ssot init packages/client --repo-id repo:acme.client --repo-name Client --docs-mode local
ssot workspace add --path packages/client
```

Identity pins the root's complete built-in catalog manifest and stores only bindings and authored documents. Client starts from the same lock and copies the verified catalog objects into its own store. The init result includes `docs_mode`, the catalog digest, counts of bound documents and copied objects, and the registry path. Workspace child bootstrap requires the root catalog to be ready and verifies it before publishing a new registry. The initialized child can be inspected by its exact path. `workspace add` verifies its root binding and enrolls it without changing its lock. An existing legacy local registry can be enrolled with its current files and behavior.

```powershell
ssot --registry root docs sync
ssot --registry repo:acme.identity docs sync
ssot --registry repo:acme.client docs sync --source pack:acme.policy
```

In this example the root has already onboarded `pack:acme.policy` using `ssot --registry root pack sync` with its normal pack selection arguments. A child `docs sync --source pack:acme.policy` reads that verified root catalog. The root requires the existing pack command to select and verify the upstream pack. Its existing local `--all` flag selects packs for the root. The global `--all-registries` flag selects registries. An aggregate preview for a pack reports its published root digest and evaluates children against it.

After a root-only sync, children continue resolving their previous locks. The explicit child sync advances the selected source as a complete revision, including both ADRs and SPECs, after checking that existing document links remain valid. With `--catalog-digest`, a child can adopt an older approved catalog even when a newer revision is current. A missing referenced document blocks the update before the lock changes. A lock-backed child's `upgrade --sync-docs` returns guidance to run `docs sync` separately, and plain schema upgrade retains the existing lock. Standalone commands retain their current behavior.

### 4.3 Sync the entire workspace

```powershell
ssot --all-registries docs sync --dry-run
ssot --all-registries docs sync
```

1. **Plan one revision.** Resolve the declared inventory and compute the exact candidate catalog from the root's upstream source. Plan the root and every child against that digest. For example, if root and children currently use A and the installed upstream supplies B, the dry run shows B for every affected registry even though it has yet to be published.
2. **Preflight every registry.** Resolve prospective ADR/SPEC bindings and existing links. Verify that each affected frozen proof will still resolve its original identity and bytes. Shared children will update their active locks. Local children will copy verified objects and update their active locks. An enrolled legacy local child adopts a local lock for the synced source while retaining its historical working files. A blocker is reported with its registry and document or proof ID. An invalid member or a blocked proof stops the batch before any registry or catalog changes.
3. **Commit root, then children.** Hold the workspace manifest lock and member locks in stable order and recheck the preflight inputs. Record the planned digest and original member set in a durable operation record. Commit the root catalog first, then each child in stable registry-ID order. Stage immutable objects and historical data before changing each active registry. Each child commit is atomic. Unchanged members are reported as current. The batch preserves modes, authored documents and all frozen snapshots and proof digests.
4. **Report and resume interruptions.** A failure after the root commit returns a nonzero exit and distinguishes committed, failed and pending members. A rerun of the same apply command resumes using the recorded digest and skips already verified commits. It rechecks membership, revisions and proofs before continuing. Conflicting edits stop the resume with the affected registry identified. A fresh input catalog cannot silently replace the revision of an unfinished operation.

For an already published extension pack, `ssot --all-registries docs sync --source pack:acme.policy` verifies and records the unchanged root catalog first, then applies it to every child. Publish or update an upstream pack with root `pack sync` before running that batch.

### 4.4 Switch modes while retaining frozen proof

```powershell
ssot --registry repo:acme.identity docs status
ssot --registry repo:acme.identity docs set-mode --mode shared
ssot --registry repo:acme.identity docs set-mode --mode shared --apply
```

For an existing local Identity registry, the first command reports its current mode. The second previews the conversion without writes. The third recomputes the plan under lock, applies it if valid, and reports the resulting mode, remapped storage, and retained proof inputs. Use `--mode local` for the reverse direction.

| Direction | Preflight and commit |
| --- | --- |
| `local → shared` | Enumerate the exact catalog and object digests required by the lock and retained managed document proofs. Verify they are available in the root store. Report missing digests and leave the child in local mode if any are unavailable. With complete inputs, commit the storage selector. Redundant copies may remain after the switch. |
| `shared → local` | Copy and verify those same catalog and document objects into the child store. Resolve the active lock and retained managed document proofs with the root disabled. Commit the storage selector only after the offline check succeeds. |

At freeze, record the governing SPECs, linked ADRs, and transitive normative document dependencies. Pin each managed entry by source catalog digest and document object digest. Retain exact authored document inputs when the gate depends on them. Later gates read the frozen closure by digest rather than looking up the child's current source lock. Certification, promotion and publication reference that same closure and record any additional document inputs used by their own gates. The digest commits to document identity and bytes. Storage placement is resolved at verification time. Published catalog objects remain available in this release. The initial CLI includes no pruning.

An existing child with per-document files first needs a one-time adoption step within `set-mode`. Map its current managed documents to verified source catalogs and prove that the effective index keeps the same IDs, dependencies and bytes. If a legacy registry intentionally mixes source revisions in a way the new lock cannot represent, report a blocker and leave it enrolled in legacy local mode. Keep historic files and snapshots in place when an older verifier uses their paths. When a required historical input needs reconstruction, accept it only from verifiable history, such as registry bytes matching the recorded `registry_sha256` and document bytes matching the recorded document hashes. Record the verified lookup separately from the old proof. If an affected proof cannot be checked, a current managed file was edited, or the authoritative source cannot be verified, stop the conversion and report the affected document or release.

Apply under ordered root and child locks. Stage objects before committing the one registry change. An interruption before commit can leave harmless unreferenced immutable objects for reuse on retry. It leaves the old mode usable. The first implementation performs no automatic deletion on conversion, including legacy files. Report which compatibility files remain and why. A mode change never rewrites frozen snapshots, certification reports, promoted snapshots, or published snapshots.

## 5. Owning packages and delivery order

| Package or area | Expected change |
| --- | --- |
| [`ssot-contracts`](../pkgs/000-contracts/ssot-contracts) | Own versioned JSON schemas and fixtures for the workspace inventory, managed document modes and imports, frozen document closures, boundary members, release inputs, proofs, receipts and aggregate outputs. Keep registry schema additions optional for existing registries. If a schema bump is required, publish the supported compatibility and migration window before use. |
| [`ssot-core`](../pkgs/030-core/ssot-core) | Own discovery and resolved registry context, inventory APIs, managed catalog and effective document resolution, init and sync dispatch, mode conversion, retention, proof loading, gate checks, snapshots, and migration support. Reuse the existing local guard and proof graph rather than cloning a gate for each registry. |
| [`ssot-cli`](../pkgs/050-cli/ssot-cli) | Own global parsing, operation capability checks, inventory and document mode commands, init, sync, release and boundary flag plumbing, structured errors, report destinations and help. Regenerate the parser manifest and CLI reference from the resulting parser. |
| [`ssot-views`](../pkgs/010-views/ssot-views) | Own aggregate bundle and graph serialization, including imported document edges and managed revision summaries. Keep current single-registry rendering. |
| [`ssot-codegen`](../pkgs/020-codegen/ssot-codegen) | Extend existing generation where it publishes contract metadata used by the CLI or other consumers. Test generated contract consistency. |
| [`ssot-mcp`](../pkgs/060-integrations/ssot-mcp) | Verify the generated CLI mirror exposes the flags and command paths. Test that workspace paths stay within the provided MCP repository boundary. Existing direct registry tools remain single-owner in the first release. |
| [`ssot-conformance`](../pkgs/040-conformance/ssot-conformance), [`tests`](../tests) | Add portable workspace conformance fixtures and integration cases for selectors, init defaults, sync modes, deduplication, reversible conversions, frozen proof retention, aggregate and release contracts. |
| [`ssot-registry`](../pkgs/070-facade/ssot-registry) | Update the umbrella release's dependency floors and smoke-test the existing executable aliases. |
| [`ssot-tui`](../pkgs/060-integrations/ssot-tui), [`ssot-lineage-graph`](../pkgs/010-views/ssot-lineage-graph) | Verify single-registry behavior stays compatible. A workspace picker and an interactive aggregate graph are follow-up UI work. |
| `ssot-pack-contracts` and `ssot-registry-pack-template` | Workspace membership and release proof require no pack distribution changes. Portability of reusable governance-pack distribution is a separate proposal. |

1. **Resolve and inventory.** Unify target resolution and default paths. Ship inventory operations, compatibility coverage, and the proposed selectors. Add shared-by-default child init, local opt-in, pinned catalog resolution, and mode-aware sync. Verify sibling and nested paths, moves, path escape rejection, and legacy standalone workflows.
2. **Aggregate.** Ship workspace validation and JSON registry bundles, then JSON/DOT graph exports with qualified IDs. Verify a broken child produces a tagged failure without hiding other member results. Verify an aggregate lifecycle request produces no writes.
3. **Compose proof and migrate safely.** Introduce typed boundary and release references, frozen digests, provenance, document closure retention, exportable proof bundles, root certification, and revocation impact. Ship both mode conversions with historical proof preflight. Verify exact frozen documents still resolve after sync and both conversions, legacy snapshots keep their bytes, unverifiable history blocks conversion, unrelated workspace members stay outside release scope, mixed-build evidence fails, and identical retries preserve state.
4. **Close delivery.** Add signed receipts, guarded status transitions, audit outputs and partial-delivery retry coverage. Exercise one workspace containing a Go service, a TypeScript client and a source-only infrastructure directory with their native tooling. CI should install the tools and invoke the project test commands. Put regression assertions in the test suite.

The compatibility gate is a standalone project with no workspace manifest running its current init, validate, test, freeze, certification, promotion and publication commands through the same executable. For workspace documents, freeze a child using catalog A, bulk sync the root and children to B, and certify against A. Verify that preview leaves state untouched, a preflight blocker prevents all registry writes, and an interrupted child apply resumes on B even when the installed upstream now supplies C. Switch the child to local, take the root store offline, and verify both A and B. Restore the root and switch back to shared with the same bindings and proof digests. Also exercise a missing object and unverifiable legacy proof. The workspace release acceptance gate is a root release certifying two component proofs while a third member remains outside that release, followed by a receipt-gated publication and a demonstrated dependent-revocation check.
