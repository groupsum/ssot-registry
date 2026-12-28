from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_workflows_build_test_pack_and_publish_lineage_graph_npm_package() -> None:
    workflow = (ROOT / ".github/workflows/prepare-release.yml").read_text(encoding="utf-8")
    assert "github.ref_protected" in workflow
    assert "needs: qualify" in workflow
    assert "id-token: write" in workflow
    assert "NPM_API_TOKEN" not in workflow
    assert "pnpm install --frozen-lockfile" in workflow
    assert workflow.index("pnpm test") < workflow.index("npm pack") < workflow.index("npm publish")
    assert "npm publish --access public --provenance --ignore-scripts release-npm-dist/*.tgz" in workflow
    assert "if: inputs.publish_to_npm" in workflow
    assert 'npm view "$TAG" dist.integrity' in workflow
    assert "gh release create" in workflow
