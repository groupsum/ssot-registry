# SSOT Decision To Scope

Use this guide for the pre-freeze planning phase. The output is a governed scope definition, not implementation.

Resolve which registry owns each decision, document, and feature before writing. Use `../workspace/guide.md` for upstream managed catalog sync. The commands below illustrate one standalone registry.

## Command discipline

- Do not spend turns rediscovering syntax with `--help` during normal SSOT work. Use the command surface and examples in this guide directly.
- Pick one verified CLI rail for the repo (`ssot`, `ssot-registry`, `ssot-cli`, or `uv run ssot`) and reuse it consistently by substituting that rail into the examples below.
- Only inspect parser or help text when the user explicitly asks about the CLI surface or when observed runtime behavior contradicts the command patterns documented here.
## Goals

- Create or update ADRs and SPECs that define the change.
- Create the target features and set their planning fields.
- Make the mapping from each ADR or SPEC to governed feature IDs explicit.

## Workflow

1. Inspect ADR, SPEC, and feature state if numbering or IDs are unclear.
2. Reserve document numbers when deterministic numbering matters.
3. Create or update repo-local ADRs and SPECs.
4. Create the governed feature rows.
5. Set planning fields with `feature plan`.
6. Link documents and features so the scope definition is inspectable.
7. If the request also includes test creation for the same scoped change, hand off to `../feature-test-linking/guide.md` after the feature rows and planning metadata exist.

## Operating rules

- Do not freeze a boundary from this guide; hand off to `../scope-to-frozen-boundary/guide.md`.
- Treat this guide as the first half of a pre-freeze scoped flow when the user asks for ADR + SPEC + feature + test setup.
- Require an explicit document-to-feature mapping in the response or links.
- Treat `feature plan --claim-tier` as the target tier the feature should eventually satisfy, not as a signal to replace lower-tier claims during later proof work.
- Prefer `ssot adr|spec create|update|sync` over editing files by hand.
- If the request already includes freeze, implementation, migration, or release work, escalate to `../e2e-change-orchestrator/guide.md`.

## Common commands

```powershell
ssot adr list .
ssot spec list .
ssot feature list .
ssot adr reserve create . --name api --start 1000 --end 1099
ssot spec reserve create . --name api --start 1000 --end 1099
ssot adr create . --title "..." --slug "..." --body-file adr-body.yaml
ssot spec create . --title "..." --slug "..." --body-file spec-body.yaml
ssot feature create . --id feat:demo.change --title "Demo change"
ssot feature plan . --ids feat:demo.change --horizon current --claim-tier T1 --target-lifecycle-stage active
ssot adr sync .
ssot spec sync .
```

## References

- `references/doc-to-feature-mapping.md`
- `references/decision-checklist.md`
