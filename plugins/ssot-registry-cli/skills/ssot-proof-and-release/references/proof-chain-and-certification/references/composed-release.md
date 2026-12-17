# Composed workspace release

This example uses an enrolled child `repo:identity`, its release `rel:0.1.0`, and a root candidate `rel:1.2.0` with local claims and evidence. Run from the workspace root. Prepare scoped boundaries and real verification evidence in their owning registries.

## Freeze the child, then the root

Save `scope.json` with the explicit membership.

```json
{"members":[{"registry_id":"repo:identity","boundary_id":"bnd:default"}]}
```

```sh
ssot --registry root boundary update --id bnd:2026q2.core --members-file scope.json
ssot --registry repo:identity boundary freeze --boundary-id bnd:default
ssot --registry root boundary freeze --boundary-id bnd:2026q2.core
```

The root boundary must still be draft when its member list changes. Root freeze fails while a listed child is draft or its snapshot is invalid. It records the qualified child boundary and its snapshot digest. Other enrolled registries remain outside this boundary.

## Certify the exact builds

1. Prepare `identity-proof.json` with the child build's immutable `source_revision`, its `artifacts` (each with `artifact_id` and `digest`), and an empty `tested_components` array for an independent child. Artifact lists can be empty for source-only releases.
2. Certify the child. Copy its returned `certification_digest` into the root's `inputs.json`. That file contains a `components` array. Each row identifies `registry_id`, `boundary_id`, `release_id`, `source_revision`, and `certification_digest`. For each required delivery, add a `delivery_requirements` row with `phase`, `registry_id`, `artifact_id`, `destination`, and `issuer`.
3. Prepare `platform-proof.json` with the root's `source_revision`, `artifacts`, and `tested_components`. Each tested row records `registry_id`, `release_id`, `source_revision`, and `artifact_digests`. The root's linked integration evidence must record the same actual component builds. A declaration in the context file alone cannot establish what ran.

```sh
ssot --registry repo:identity release certify --release-id rel:0.1.0 --proof-context-file identity-proof.json
ssot --registry root release update --id rel:1.2.0 --inputs-file inputs.json
ssot --registry root release certify --release-id rel:1.2.0 --proof-context-file platform-proof.json
```

Root certification pins the child certification bundles and verifies the root's local proof and matching build evidence. The root inputs become immutable after certification.

## Progress the release and verify closure

For this example, the declared delivery requirement is at publication. The trusted delivery system performs the actual delivery and returns a signed receipt array in `receipts.json`. Each receipt's `payload` identifies the phase, root release, artifact's owning release, artifact ID and digest, destination, issuer, outcome, and receipt locator. Its `signature` covers the canonical payload. Install `ssot-core[delivery]` for receipt verification and use the root's `.ssot/receipt-issuers.json` for the trusted issuer keys.

```sh
ssot --registry root release promote --release-id rel:1.2.0
ssot --registry root release publish --release-id rel:1.2.0 --receipts-file receipts.json
ssot --registry root release verify-local --release-id rel:1.2.0 --blocking --no-write-artifacts
ssot --all-registries validate --write-report
```

Supply `--receipts-file` to `promote` when promotion has delivery requirements. A failed gate blocks subsequent progression. Root progression changes only the root release. If a child certification is later revoked, aggregate validation reports a `REVOKED_DEPENDENCY` and further proof checks fail while the historical snapshots remain available.
