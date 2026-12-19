#!/usr/bin/env python3
"""Adversarial offline checks for shared-core sync in the v5 installer."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import project_install as pi  # noqa: E402

CORE_REL = Path("core") / "workflow.md"
CORE_SHA = hashlib.sha256((ROOT / CORE_REL).read_bytes()).hexdigest()


def snapshot_tree(root: Path):
    result = {}
    for path in sorted(root.rglob("*"), key=lambda item: str(item)):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[rel] = ("symlink", path.readlink())
        elif path.is_dir():
            result[rel] = ("dir", None)
        else:
            result[rel] = ("file", path.read_bytes())
    return result


def copy_package(dest: Path):
    shutil.copytree(
        ROOT,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"),
    )


class InstallerSharedCoreSyncTests(unittest.TestCase):
    def test_install_carries_core_and_installed_hook_matches_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "Project With Spaces"
            nested = project / "deep" / "nested"
            nested.mkdir(parents=True)
            result, code = pi.install_project(project)
            self.assertEqual(code, 0, result)
            self.assertIn("core/workflow.md", pi.SKILL_FILES)
            installed_core = project / ".factory" / "skills" / "bla-bla-bla" / CORE_REL
            self.assertEqual(installed_core.read_bytes(), (ROOT / CORE_REL).read_bytes())
            check, check_code = pi.check_project(project)
            self.assertEqual(check_code, 0, check)
            self.assertEqual(check["files_verified"], str(len(pi.SKILL_FILES)))

            payload = json.dumps(
                {"hook_event_name": "UserPromptSubmit", "prompt": "Help me plan the launch from these notes."}
            ).encode("utf-8")
            run = subprocess.run(
                [sys.executable, "-B", str(project / ".factory" / "hooks" / "bla-bla-bla-prompt.py")],
                cwd=str(nested),
                input=payload,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stderr, b"")
            context = json.loads(run.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(context, installed_core.read_text(encoding="utf-8"))

            uninstall, uninstall_code = pi.uninstall_project(project)
            self.assertEqual(uninstall_code, 0, uninstall)
            self.assertFalse(installed_core.exists())
            self.assertFalse((installed_core.parent).exists())

    def test_drifted_package_is_refused_before_any_target_write(self):
        cases = {
            "skill-core": ("SKILL.md", "INVENTORY FIRST", "INVENTORY LATER"),
            "core-file": ("core/workflow.md", "INVENTORY FIRST", "INVENTORY LATER"),
            "hook-context": ("hooks/bla-bla-bla-prompt.py", "INVENTORY FIRST", "INVENTORY LATER"),
            "hook-version": (
                "hooks/bla-bla-bla-prompt.py",
                'WORKFLOW_VERSION = "bla-bla-bla-workflow-v5.1"',
                'WORKFLOW_VERSION = "bla-bla-bla-workflow-v9"',
            ),
            "hook-hash": (
                "hooks/bla-bla-bla-prompt.py",
                'WORKFLOW_CORE_SHA256 = "' + CORE_SHA + '"',
                'WORKFLOW_CORE_SHA256 = "' + ("0" * 64) + '"',
            ),
            "skill-missing-end-marker": ("SKILL.md", "<!-- END SHARED CORE -->", "<!-- END CORE -->"),
        }
        for label, (rel, old, new) in cases.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                package = Path(tmp) / "package"
                project = Path(tmp) / "project"
                copy_package(package)
                project.mkdir()
                target = package / rel
                raw = target.read_text(encoding="utf-8")
                self.assertIn(old, raw)
                target.write_text(raw.replace(old, new, 1), encoding="utf-8")
                before = snapshot_tree(project)
                result = subprocess.run(
                    [sys.executable, "-B", str(package / "project_install.py"), "install", "--target", str(project)],
                    cwd=str(package),
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode, 1, (label, result.stdout, result.stderr))
                self.assertIn("status: error", result.stderr)
                self.assertIn("shared core", result.stderr)
                self.assertEqual(snapshot_tree(project), before, label)

    def test_installed_core_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            pi.install_project(project)
            core = project / ".factory" / "skills" / "bla-bla-bla" / CORE_REL
            core.write_bytes(core.read_bytes() + b"\nTampered.\n")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.check_project(project)
            with self.assertRaises(pi.InstallError):
                pi.uninstall_project(project)
            self.assertEqual(snapshot_tree(project), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
