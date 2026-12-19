#!/usr/bin/env python3
"""Static contract checks for the v6 shared workflow wording in SKILL.md."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkillTextContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.core = (ROOT / "core" / "workflow.md").read_text(encoding="utf-8")

    def test_brief_remains_private_and_not_printed(self):
        self.assertIn("Keep a short private brief", self.core)
        self.assertIn("never print it, a checklist, or process preambles", self.core)
        self.assertNotIn("make the brief explicit", self.text.lower())
        self.assertIn("Plans and requested deliverables belong in the answer", self.core)

    def test_lookup_success_keeps_corroborated_facts_verified(self):
        self.assertIn("If lookup is unavailable, forbidden, or fails, proceed offline, mark only affected claims unverified", self.core)
        self.assertIn("keep corroborated facts", self.core)
        self.assertIn("never treat snippets or errors as verified evidence", self.core)
        self.assertIn("No API key is required", self.core)

    def test_manual_entry_point_embeds_the_shared_core(self):
        self.assertIn("<!-- BEGIN SHARED CORE -->", self.text)
        self.assertIn("<!-- END SHARED CORE -->", self.text)
        self.assertIn(self.core, self.text)
        self.assertIn("installation rejects drift", self.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
