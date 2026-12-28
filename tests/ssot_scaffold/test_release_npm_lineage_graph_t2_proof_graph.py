from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_workflows_build_test_pack_and_publish_lineage_graph_npm_package() -> None:
    workflow = (ROOT / ".github/workflows/prepare-release.yml").read_text(encoding="utf-8")
    assert "reusable-monorepo-npm-release.yml@" in workflow
    assert "package-id: npm-ssot-registry-lineage-graph" in workflow
    assert "id-token: write" in workflow
    assert "NPM_API_TOKEN" not in workflow
    assert "release-id: ${{ inputs.release_id }}" in workflow
    assert "publish: ${{ inputs.publish_to_npm }}" in workflow
    assert "create-release: ${{ inputs.create_github_release }}" in workflow
    assert workflow.count("default: false") == 2
    assert "steps:" not in workflow
