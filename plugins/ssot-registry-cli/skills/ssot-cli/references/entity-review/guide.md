# SSOT Entity Review

Use this guide for quality and readiness checks across entity types.

## Command discipline

- Do not spend turns rediscovering syntax with `--help` during normal SSOT work. Use the command surface and examples in this guide directly.
- Pick one verified CLI rail for the repo (`ssot`, `ssot-registry`, `ssot-cli`, or `uv run ssot`) and reuse it consistently by substituting that rail into the examples below.
- Only inspect parser or help text when the user explicitly asks about the CLI surface or when observed runtime behavior contradicts the command patterns documented here.
## Command surface

- Core inspection: `<entity> get`, `<entity> list`
- Review-focused verbs: `profile evaluate`, `profile verify`, `claim evaluate`, `claim set-status`, `claim set-tier`, `evidence verify`, `risk mitigate|accept|retire`
- Repo-level guard: `validate`

## Workflow

1. Start with `get`/`list` on in-scope entities.
2. Run review verbs for the entity families that support them.
3. Check linked proof-chain context (feature, claim, test, evidence) where release-readiness is implied.
4. Run `ssot-registry validate .` before finalizing findings.

## Operating rules

- Separate factual inspection from judgment: list/get first, evaluate/verify second.
- If the user asks for broad lifecycle execution from decision to release, escalate to `../e2e-change-orchestrator/guide.md` (or `../e2e-portable-lifecycle/guide.md` when test-framework-agnostic status convergence is required).
- If review results require mutating a single entity family, route to that entity guide.
- Keep review outputs actionable: state what fails, why, and what command can fix it.

## Examples

```powershell
ssot-registry profile evaluate . --id prof:security.default
ssot-registry claim evaluate . --id clm:demo.login.t1
ssot-registry evidence verify . --id evd:demo.login.pytest
ssot-registry validate . --write-report
```
