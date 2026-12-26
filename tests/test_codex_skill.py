"""Offline project skill checks. Discovery layout is not a claim of model selection."""
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import codex_skill_install as ci


class SkillTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="skill project ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_discoverable_layout_and_exact_body(self):
        self.assertEqual(ci.apply("install", self.root), "installed")
        files = list(self.root.glob(".agents/skills/*/SKILL.md"))
        self.assertEqual(len(files), 1)
        header, body = files[0].read_bytes().split(b"\n---\n\n", 1)
        start, name, description = header.decode().splitlines()
        self.assertEqual(start, "---")
        self.assertEqual(name, "name: " + files[0].parent.name)
        self.assertTrue(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", files[0].parent.name))
        self.assertLessEqual(len(files[0].parent.name), 64)
        self.assertTrue(description.startswith("description: "))
        self.assertLessEqual(len(description), 1024)
        for word in ("judgment", "supplied files", "prompt-only", "lookups", "calculations", "opt-outs"):
            self.assertIn(word, description)
        self.assertEqual(body, (ROOT / "core/workflow.md").read_bytes())
        for rel in ("scripts/context_search.py", "scripts/validate_evidence.py", "references/context.md"):
            self.assertEqual((self.root / ci.HELPERS / rel).read_bytes(), (ROOT / rel).read_bytes())
        self.assertEqual(list(self.root.rglob("SKILL.md")), files)
        for name in (".codex", "AGENTS.md", ".factory/hooks.json"):
            self.assertFalse((self.root / name).exists())
        ci.apply("uninstall", self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_preserve_project_files_and_preexisting_directories(self):
        foreign = self.root / ".agents/skills/other/SKILL.md"
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(b"other")
        (self.root / ".factory").mkdir()
        self.assertEqual(ci.apply("install", self.root, True), "would-install")
        self.assertFalse((self.root / ci.ENTRY).exists())
        ci.apply("install", self.root)
        self.assertEqual(ci.apply("install", self.root), "already-installed")
        self.assertEqual(ci.apply("uninstall", self.root, True), "would-uninstall")
        self.assertEqual(ci.apply("check", self.root), "ok")
        ci.apply("uninstall", self.root)
        self.assertEqual(ci.apply("uninstall", self.root), "already-absent")
        self.assertEqual(foreign.read_bytes(), b"other")
        self.assertEqual(list((self.root / ".factory").iterdir()), [])

    def test_conflict_refused_without_writes(self):
        path = self.root / ci.ENTRY
        path.parent.mkdir(parents=True)
        path.write_bytes(b"existing")
        with self.assertRaises(ci.package.InstallError):
            ci.apply("install", self.root)
        self.assertEqual(path.read_bytes(), b"existing")
        self.assertFalse((self.root / ".factory").exists())

    def test_edited_skill_not_removed(self):
        ci.apply("install", self.root)
        path = self.root / ci.ENTRY
        path.write_bytes(b"edited")
        for action in ("check", "uninstall"):
            with self.assertRaises(ci.package.InstallError):
                ci.apply(action, self.root)
        self.assertEqual(path.read_bytes(), b"edited")

    def test_no_user_install(self):
        with patch.object(Path, "home", return_value=self.root):
            with self.assertRaises(ci.package.InstallError):
                ci.apply("install", self.root)
        self.assertEqual(list(self.root.iterdir()), [])
