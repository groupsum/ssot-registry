"""Check the two public Codex skills and their on-demand procedures."""

import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "plugins" / "ssot-registry-cli" / "skills"


class TestSSOTCLIPlugin(unittest.TestCase):
    def test_public_skills_and_routes(self) -> None:
        entries = list(SKILLS.rglob("SKILL.md"))
        self.assertCountEqual(
            [p.parent.relative_to(SKILLS).as_posix() for p in entries],
            ["ssot-cli", "ssot-proof-and-release"],
        )
        for entry in entries:
            body = entry.read_text(encoding="utf-8")
            self.assertIn(f"\nname: {entry.parent.name}\n", body)
            guides = set(entry.parent.glob("references/*/guide.md"))
            self.assertTrue(guides)
            links = re.findall(r"\((references/[^)]+/guide\.md)\)", body)
            self.assertEqual(guides, {entry.parent / link for link in links})

    def test_local_links_and_procedure_ids(self) -> None:
        for doc in SKILLS.rglob("*.md"):
            body = doc.read_text(encoding="utf-8")
            for link in re.findall(r"[(`]((?:\.\./|references/)[\w./-]+\.md)[)`]", body):
                self.assertTrue((doc.parent / link).is_file(), (doc, link))
        mapping = SKILLS / "ssot-cli/references/e2e-change-orchestrator/references/capability-map.yaml"
        ids = re.findall(r"^  ssot-([\w-]+):", mapping.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertTrue(ids)
        for key in ids:
            self.assertEqual(len(list(SKILLS.glob(f"*/references/{key}/guide.md"))), 1, key)
