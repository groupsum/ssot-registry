---
name: ssot-cli
description: Use for SSOT discovery, ADRs, decisions, specs, features, tests, feature-test links, boundaries, change orchestration, implementation and migration.
---

# SSOT CLI

Identify the owning registry and the requested stopping point. Keep discovery read-only. Use the repository's verified SSOT command consistently and make registry changes through the CLI. Read only the guides needed for the current step.

## Find and trace records

- Resolve [workspace ownership](references/workspace/guide.md) and [CLI conventions](references/registry-cli/guide.md).
- [List](references/entity-list/guide.md) or [inspect](references/entity-get/guide.md) records, [review](references/entity-review/guide.md) completeness or [analyze](references/entity-analyze/guide.md) impact.

## Define the change

- Translate a [decision into scope](references/decision-to-scope/guide.md). Maintain [related documents](references/adr-spec-crud/guide.md), [ADRs](references/adr/guide.md) and [specs](references/spec/guide.md).
- [Create or edit features](references/feature-crud/guide.md), inspect the [feature plan](references/feature/guide.md), record [issues](references/issue/guide.md) and assess [risks](references/risk/guide.md).
- Define [profiles](references/profile/guide.md) and [tests](references/test/guide.md). [Link tests to features](references/feature-test-linking/guide.md) and verify both ends.
- Review [boundary membership](references/boundary/guide.md) before [freezing scope](references/scope-to-frozen-boundary/guide.md).

## Execute and resume

For multi-phase work use the [change orchestrator](references/e2e-change-orchestrator/guide.md) or [portable lifecycle](references/e2e-portable-lifecycle/guide.md). Respect dependencies, serialize registry writes and resume at the first unmet gate.

Use [registry upgrades](references/registry-upgrade/guide.md) for schema migration. For [implementation and data migration](references/implementation-and-migration-delivery/guide.md), work against the frozen scope and run required tests. Record actual results and unresolved gaps.

When proof or closure is requested, pass registry, boundary, test results and artifact identifiers to [SSOT Proof and Release](../ssot-proof-and-release/SKILL.md).
