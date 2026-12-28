# Governed releases

Use the [workspace profile](../.github/monorepo.toml) and its pinned Actions catalog. The repository uses the initial root registry profile. CI verifies the indexed Python and npm members, tests installed candidates, and records each registry report digest and candidate SHA in the associated manifest.

## Preparation

1. Work from a reviewed protected master revision. The shared dispatch guards require a protected ref even for a dry run. If master is unprotected, stop before dispatch.
2. Use the locked SSOT CLI to review the boundary, tests, claims and supporting evidence. Freeze the scope through SSOT governance and review the resulting patch. Inspect `uv run --locked ssot registry sync-statuses . --dry-run`. A passing test does not authorize promotion of a reserved claim.
3. For Python preparation, supply the release ID to [release-prepare.yml](../.github/workflows/release-prepare.yml). It requires one reviewed `release-preparation` document linked to the release with matching `release_id`, frozen `boundary_ids` and one indexed Python `package_id`. Use the version PR to update the manifest and lock together.
4. Verify the proposed artifacts, boundary tests, dependency closure, and approval evidence. For promotion, bind the exact distribution filenames and SHA-256 values to the version, registry, release ID and frozen boundaries. Verify the publisher identity at the destination before requesting a live upload.

## Publication

- [release.yml](../.github/workflows/release.yml) targets the fixed `pypi` environment. Keep `publish_pypi` off for qualification.
- [prepare-release.yml](../.github/workflows/prepare-release.yml) is the lineage viewer caller. Keep `publish_to_npm` off to retain and dry-run the tested tarball. Publication requires a promoted release ID with registry `registry.npmjs.org`, tag `latest` and only the matching scoped distribution. The npm publisher uses the `npm` environment. GitHub release attachment is optional.
- Both publisher environments allow master only and require approval by @cobycloud. Self-review is permitted. Verify registry readback and the closure artifact, review the SSOT publication patch and land it through a PR. A successful upload alone does not persist SSOT closure.
