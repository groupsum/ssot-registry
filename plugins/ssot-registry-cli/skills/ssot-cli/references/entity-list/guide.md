# SSOT Entity List

Use this guide when the request is inventory-shaped: "list all", "show current", "what exists", or "what is missing".

## Command discipline

- Do not spend turns rediscovering syntax with `--help` during normal SSOT work. Use the command surface and examples in this guide directly.
- Pick one verified CLI rail for the repo (`ssot`, `ssot-registry`, `ssot-cli`, or `uv run ssot`) and reuse it consistently by substituting that rail into the examples below.
- Only inspect parser or help text when the user explicitly asks about the CLI surface or when observed runtime behavior contradicts the command patterns documented here.
## Command surface

- `adr list`, `spec list`, `feature list`, `profile list`, `test list`, `issue list`, `claim list`, `evidence list`, `risk list`, `boundary list`, `release list`

## Workflow

1. Determine which entity families are in scope.
2. Run one `list` command per requested family instead of mixing manual file scans.
3. Apply filters/format options when available to keep output focused.
4. Summarize totals and key slices (for example current vs explicit horizons for features).

## Operating rules

- Prefer multiple narrow list commands over one broad dump.
- Keep output tied to user intent: IDs and titles for inventories, status/lifecycle for health views.
- If the user asks for relationships across families, escalate to `../entity-analyze/guide.md`.
- If a list request becomes a mutation request for one entity family, route to that entity guide (`../adr/guide.md`, `../spec/guide.md`, `../feature/guide.md`, `../profile/guide.md`, `../test/guide.md`, `../issue/guide.md`, `../../../ssot-proof-and-release/references/claim/guide.md`, `../../../ssot-proof-and-release/references/evidence/guide.md`, `../risk/guide.md`, `../boundary/guide.md`, `../../../ssot-proof-and-release/references/release/guide.md`).

## Examples

```powershell
ssot-registry feature list .
ssot-registry test list .
ssot-registry --output-format csv claim list .
```
