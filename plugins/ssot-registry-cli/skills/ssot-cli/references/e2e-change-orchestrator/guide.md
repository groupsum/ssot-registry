# SSOT E2E Change Orchestrator

The capability map and saved plans retain legacy `ssot-*` procedure IDs for compatibility. Strip the prefix and open the corresponding `../<id>/guide.md`. For claim, evidence and release use `../../../ssot-proof-and-release/references/<id>/guide.md`. These IDs are internal to the plan.

Use this guide when the request spans multiple SSOT phases. Treat this as a deterministic workflow engine with explicit gates, scheduling policy, and replan behavior.

Resolve the workspace and registry owner before planning. Record the registry ID on each owned step, boundary, release, and artifact so resumed commands target the same owner. Route inventory and catalog work to `../workspace/guide.md`, schema migration to `../registry-upgrade/guide.md`, and composition to `../../../ssot-proof-and-release/references/proof-chain-and-certification/guide.md`. Maintain child-before-root dependencies for composed freeze and certification. Run aggregate validation at closure to check missing or revoked cross-registry references.

## Command discipline

- Do not spend turns rediscovering syntax with `--help` during normal SSOT work. Use the command surface and examples in this guide directly.
- Pick one verified CLI rail for the repo (`ssot`, `ssot-registry`, `ssot-cli`, or `uv run ssot`) and reuse it consistently by substituting that rail into the examples below.
- Only inspect parser or help text when the user explicitly asks about the CLI surface or when observed runtime behavior contradicts the command patterns documented here.
## Canonical order

1. Decision and scope definition
2. ADR and SPEC authoring or sync
3. Feature creation and target setting
4. Boundary creation and freeze
5. Frozen-scope delivery: runtime implementation plus required tests
6. Claim, test, and evidence closure
7. Release creation and certification
8. Promotion and publication
9. Closure verification

## Orchestration loop

1. Classify request intent and identify in-scope entities/phases.
2. Build an execution DAG from `references/capability-map.yaml`.
3. Schedule steps using `references/dispatch-policy.md`:
   - serialize writes
   - parallelize read-only steps where safe
4. Execute steps in topological order with barrier gates.
5. Persist run progress in a structure compatible with `references/run-state-schema.json`.
6. On failure, stop progression, record blocker, and replan from the failed gate.

## Routing rules

- Route single-family requests to entity guides:
  - `../adr/guide.md`, `../spec/guide.md`, `../feature/guide.md`, `../profile/guide.md`, `../test/guide.md`, `../issue/guide.md`, `../../../ssot-proof-and-release/references/claim/guide.md`, `../../../ssot-proof-and-release/references/evidence/guide.md`, `../risk/guide.md`, `../boundary/guide.md`, `../../../ssot-proof-and-release/references/release/guide.md`.
- Use `../decision-to-scope/guide.md` for ADR/SPEC + initial feature targeting.
- Use `../scope-to-frozen-boundary/guide.md` for target setting through freeze.
- Use `../implementation-and-migration-delivery/guide.md` for post-freeze runtime implementation and required-test delivery.
- Use `../../../ssot-proof-and-release/references/proof-chain-and-certification/guide.md` for proof closure and release gates.
- Use `../e2e-portable-lifecycle/guide.md` for repeatable, test-framework-agnostic full lifecycle with mandatory status synchronization.
- Keep `the entity-get, entity-list, entity-review and entity-analyze guides` as read-oriented wrappers.

## Operating rules

- Default execution mode is fail-closed safe.
- Reject skipped gates unless the user explicitly asks for partial workflow coverage.
- Treat freeze as the point where scope stops changing; after freeze, implementation should satisfy the frozen target instead of rewriting scope.
- Treat post-freeze delivery as a required middle phase unless the runtime implementation and functional tests already exist and are evidenced.
- Allow code-first or tests-first delivery, but do not enter verification, proof closure, certification, promotion, or publication until both the frozen-scope runtime code and its required tests are complete.
- Required tests must cover happy paths, unhappy paths, valid and invalid inputs, expected outputs, and observable behavior. Add performance and conformance tests when requested by the user, required by a feature, or required by the target claim tier.
- If a breaking schema change is requested, require a schema version bump and upgrade-path coverage.
- If the request says "fully featured" or "fully conformant", require docs, targets, freeze, implementation, migration, functional tests, required performance/conformance tests, proof links, and clean release progression.
- Require `registry sync-statuses --dry-run` then `registry sync-statuses` after test/evidence updates and after publish, followed by `validate --write-report`.
- Never continue from failed certify/promote/publish gates.

## Output contract

- State the current phase and the next required gate.
- State which steps ran sequentially vs in parallel and why.
- Call out missing artifacts explicitly: ADRs, SPECs, features, frozen boundary, migrations, tests, claims, evidence, release rows, or closure outputs.
- Prefer fail-closed wording over optimistic assumptions.
- When blocked, provide exact remediation commands and the `resume_from_step`.

## References

- `references/lifecycle-order.md`
- `references/repo-touchpoints.md`
- `references/trigger-phrases.md`
- `references/capability-map.yaml`
- `references/dispatch-policy.md`
- `references/run-state-schema.json`
