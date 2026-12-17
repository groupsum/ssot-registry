---
name: ssot-proof-and-release
description: Use for SSOT proof chains, evidence, claims, sealing, certification, release promotion, publishing, revocation and closure.
---

# SSOT Proof and Release

Identify the owning registry, frozen boundary, release and last authorized gate. For a readiness check, inspect existing records without changing them. Load only the relevant procedures.

1. Confirm implementation and required tests against the frozen scope. Return missing work to [SSOT CLI](../ssot-cli/SKILL.md). Never infer a passing test from a link.
2. Verify [evidence](references/evidence/guide.md) against actual artifacts and digests. Check [claim membership](references/claim/guide.md), [link evidence and evaluate claims](references/claim-evidence-linking/guide.md), then evaluate required profiles.
3. For [closure](references/e2e-release-closure/guide.md), preview `registry sync-statuses --dry-run`, review the changes before applying them and validate the resulting registry with `validate --write-report`.
4. Follow the [proof chain and certification procedure](references/proof-chain-and-certification/guide.md) to seal the tested state. Verify immutable inputs, provenance and required signed receipts. Certify children before the composed root and validate cross-registry references.
5. Follow the [release commands](references/release/guide.md) for membership, certification, promotion, publication or revocation. Advance through `release certify`, `release promote` and `release publish` in order, only as authorized. SSOT publication alone does not establish external package delivery.

Stop at a failed gate. Recheck state before resuming. Report the verified release ID, evidence locations, last successful gate and any blocker.
