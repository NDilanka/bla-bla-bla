#!/usr/bin/env python3
"""Offline tests for the hook-based bla-bla-bla project installer."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import project_install as pi  # noqa: E402

SCRIPT = ROOT / "project_install.py"
SKILL_DIR_REL = Path(".factory") / "skills" / "bla-bla-bla"


def snapshot_tree(root: Path):
    result = {}
    for path in sorted(root.rglob("*"), key=lambda item: str(item)):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            result[rel] = ("dir", None)
        else:
            result[rel] = ("file", path.read_bytes())
    return result


def run_cli(args, cwd):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT)] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=30,
    )


class HookProjectInstallTests(unittest.TestCase):
    def test_fresh_install_check_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            result, code = pi.install_project(project)
            self.assertEqual(code, 0)
            self.assertEqual(result["status"], "installed")
            self.assertEqual(result["hook"], ".factory/hooks/bla-bla-bla-prompt.py")
            self.assertEqual(result["hooks_json"], "created")
            self.assertFalse((project / "AGENTS.md").exists())

            for rel in pi.SKILL_FILES:
                self.assertEqual((project / SKILL_DIR_REL / rel).read_bytes(), (ROOT / rel).read_bytes())
            hook_installed = project / ".factory" / "hooks" / "bla-bla-bla-prompt.py"
            self.assertEqual(hook_installed.read_bytes(), (ROOT / "hooks" / "bla-bla-bla-prompt.py").read_bytes())

            hooks_path = project / ".factory" / "hooks.json"
            config = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertEqual(set(config.keys()), {"UserPromptSubmit"})
            self.assertEqual(len(config["UserPromptSubmit"]), 1)
            hooks = config["UserPromptSubmit"][0]["hooks"]
            self.assertEqual(len(hooks), 1)
            entry = hooks[0]
            self.assertEqual(entry["type"], "command")
            self.assertEqual(entry["command"], pi.hook_command(project))
            self.assertEqual(entry["timeout"], pi.HOOK_TIMEOUT)
            self.assertEqual(entry["onFailure"], "continue")
            state = json.loads((project / pi.STATE_REL).read_text(encoding="utf-8"))
            self.assertEqual(state["hook_event"], "UserPromptSubmit")
            self.assertEqual(state["hooks_json"]["path"], ".factory/hooks.json")

            check_result, check_code = pi.check_project(project)
            self.assertEqual(check_code, 0, check_result)
            self.assertEqual(check_result["status"], "ok")
            self.assertEqual(check_result["hook_event"], "UserPromptSubmit")
            self.assertEqual(check_result["files_verified"], "6")

            uninstall_result, uninstall_code = pi.uninstall_project(project)
            self.assertEqual(uninstall_code, 0, uninstall_result)
            self.assertEqual(uninstall_result["status"], "uninstalled")
            self.assertEqual(list(project.iterdir()), [])

            again_result, again_code = pi.uninstall_project(project)
            self.assertEqual(again_code, 0)
            self.assertEqual(again_result["status"], "already-absent")
            absent_check, absent_code = pi.check_project(project)
            self.assertEqual(absent_code, 1)
            self.assertEqual(absent_check["status"], "not-installed")

    def test_existing_files_and_hooks_dir_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "AGENTS.md").write_bytes(b"# Existing rules\r\n- Keep me.\r\n")
            (project / "README.md").write_text("keep me\n", encoding="utf-8")
            (project / ".factory").mkdir()
            (project / ".factory" / "settings.json").write_text('{"x": 1}\n', encoding="utf-8")
            (project / ".factory" / "hooks").mkdir()
            (project / ".factory" / "hooks" / "other-hook.py").write_text("# other hook\n", encoding="utf-8")
            (project / ".factory" / "skills" / "other-skill").mkdir(parents=True)
            (project / ".factory" / "skills" / "other-skill" / "SKILL.md").write_text("# other\n", encoding="utf-8")
            before = snapshot_tree(project)

            result, code = pi.install_project(project)
            self.assertEqual(code, 0, result)
            self.assertEqual((project / "AGENTS.md").read_bytes(), b"# Existing rules\r\n- Keep me.\r\n")
            self.assertEqual((project / ".factory" / "hooks" / "other-hook.py").read_text(encoding="utf-8"), "# other hook\n")
            self.assertTrue((project / ".factory" / "hooks.json").is_file())
            self.assertTrue((project / ".factory" / "hooks" / "bla-bla-bla-prompt.py").is_file())

            uninstall_result, uninstall_code = pi.uninstall_project(project)
            self.assertEqual(uninstall_code, 0, uninstall_result)
            self.assertEqual(snapshot_tree(project), before)

    def test_conflict_existing_hooks_json_refused_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / ".factory").mkdir(parents=True)
            hooks = project / ".factory" / "hooks.json"
            hooks.write_bytes(b'{\n  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "echo hi"}]}]\n}\n')
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)

    def test_conflict_existing_skill_hook_and_parent_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            skill_dir = project / SKILL_DIR_REL
            skill_dir.mkdir(parents=True)
            (skill_dir / "user.txt").write_text("mine\n", encoding="utf-8")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / ".factory" / "hooks").mkdir(parents=True)
            (project / ".factory" / "hooks" / "bla-bla-bla-prompt.py").write_text("mine\n", encoding="utf-8")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / ".factory").write_text("not a dir\n", encoding="utf-8")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / ".factory").mkdir(parents=True)
            (project / ".factory" / "hooks").write_text("not a dir\n", encoding="utf-8")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)

    def test_repeat_install_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            pi.install_project(project)
            first = snapshot_tree(project)
            result, code = pi.install_project(project)
            self.assertEqual(code, 0)
            self.assertEqual(result["status"], "already-installed")
            self.assertEqual(snapshot_tree(project), first)
            config = json.loads((project / ".factory" / "hooks.json").read_text(encoding="utf-8"))
            self.assertEqual(len(config["UserPromptSubmit"]), 1)

    def test_dry_run_makes_no_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "AGENTS.md").write_bytes(b"existing\n")
            before = snapshot_tree(project)
            result, code = pi.install_project(project, dry_run=True)
            self.assertEqual(code, 0)
            self.assertEqual(result["status"], "would-install")
            self.assertEqual(snapshot_tree(project), before)
            pi.install_project(project)
            installed = snapshot_tree(project)
            result, code = pi.uninstall_project(project, dry_run=True)
            self.assertEqual(code, 0)
            self.assertEqual(result["status"], "would-uninstall")
            self.assertEqual(snapshot_tree(project), installed)
            check_result, check_code = pi.check_project(project)
            self.assertEqual(check_code, 0)
            self.assertEqual(check_result["status"], "ok")

    def test_tampered_install_conflicts_without_changes(self):
        targets = [
            SKILL_DIR_REL / "core" / "workflow.md",
            SKILL_DIR_REL / "references" / "context.md",
            Path(".factory") / "hooks" / "bla-bla-bla-prompt.py",
            Path(".factory") / "hooks.json",
        ]
        for rel in targets:
            with self.subTest(rel=rel.as_posix()):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp) / "project"
                    project.mkdir()
                    pi.install_project(project)
                    (project / rel).write_bytes(b"tampered\n")
                    before = snapshot_tree(project)
                    with self.assertRaises(pi.InstallError):
                        pi.check_project(project)
                    with self.assertRaises(pi.InstallError):
                        pi.install_project(project)
                    with self.assertRaises(pi.InstallError):
                        pi.uninstall_project(project)
                    self.assertEqual(snapshot_tree(project), before)

    def test_install_rollback_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "AGENTS.md").write_bytes(b"original rules\n")
            project_before = snapshot_tree(project)
            real_write = pi._atomic_write

            def fail_state(path, data, mode=None):
                if path.name == "bla-bla-bla-hook.json":
                    raise OSError("simulated state write failure")
                return real_write(path, data, mode=mode)

            with mock.patch.object(pi, "_atomic_write", side_effect=fail_state):
                with self.assertRaises(OSError):
                    pi.install_project(project)
            self.assertEqual(snapshot_tree(project), project_before)

    def test_uninstall_rollback_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "AGENTS.md").write_bytes(b"original rules\n")
            pi.install_project(project)
            before = snapshot_tree(project)
            state_file = project / pi.STATE_REL
            real_unlink = Path.unlink

            def fail_state_unlink(self, *args, **kwargs):
                if self == state_file:
                    raise OSError("simulated state unlink failure")
                return real_unlink(self, *args, **kwargs)

            with mock.patch.object(Path, "unlink", fail_state_unlink):
                with self.assertRaises(OSError):
                    pi.uninstall_project(project)
            self.assertEqual(snapshot_tree(project), before)

    def test_user_added_files_preserved_on_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            pi.install_project(project)
            user_note = project / ".factory" / "hooks" / "user-note.txt"
            user_note.write_text("keep me\n", encoding="utf-8")
            result, code = pi.uninstall_project(project)
            self.assertEqual(code, 0, result)
            self.assertEqual(result["status"], "uninstalled")
            self.assertEqual(user_note.read_text(encoding="utf-8"), "keep me\n")
            self.assertFalse((project / ".factory" / "hooks" / "bla-bla-bla-prompt.py").exists())
            self.assertFalse((project / ".factory" / "hooks.json").exists())
            self.assertFalse((project / SKILL_DIR_REL).exists())
            self.assertFalse((project / pi.STATE_REL).exists())

    def test_no_state_artifacts_conflict(self):
        for setup in ("skill", "hook", "hooks_json"):
            with self.subTest(setup=setup):
                with tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp) / "project"
                    project.mkdir()
                    if setup == "skill":
                        (project / SKILL_DIR_REL).mkdir(parents=True)
                    elif setup == "hook":
                        (project / ".factory" / "hooks").mkdir(parents=True)
                        (project / ".factory" / "hooks" / "bla-bla-bla-prompt.py").write_text("x", encoding="utf-8")
                    else:
                        (project / ".factory").mkdir(parents=True)
                        (project / ".factory" / "hooks.json").write_text('{"UserPromptSubmit":[{"hooks":[{"type":"command","command":"python bla-bla-bla-prompt.py"}]}]}\n', encoding="utf-8")
                    before = snapshot_tree(project)
                    with self.assertRaises(pi.InstallError):
                        pi.check_project(project)
                    with self.assertRaises(pi.InstallError):
                        pi.uninstall_project(project)
                    self.assertEqual(snapshot_tree(project), before)

    def test_install_state_conflict_without_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            (project / ".factory").mkdir(parents=True)
            (project / pi.STATE_REL).write_text("{}", encoding="utf-8")
            before = snapshot_tree(project)
            with self.assertRaises(pi.InstallError):
                pi.install_project(project)
            self.assertEqual(snapshot_tree(project), before)

    def test_platform_hook_command_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "Project With Spaces"
            project.mkdir()
            script = os.path.abspath(str(project / pi.HOOK_REL))
            exe = os.path.abspath(sys.executable)
            windows = pi.hook_command(project, True)
            posix = pi.hook_command(project, False)
            self.assertEqual(windows, '"%s" "%s"' % (exe, script))
            self.assertEqual(posix, pi._posix_quote(exe) + " " + pi._posix_quote(script))
            self.assertTrue(windows.startswith('"') and windows.endswith('"'))
            self.assertIn("Project With Spaces", windows)
            self.assertIn("Project With Spaces", posix)
            for windows_flag in (True, False):
                data = json.loads(pi.hooks_json_bytes(project, windows_flag).decode("utf-8"))
                self.assertEqual(set(data.keys()), {"UserPromptSubmit"})
                entry = data["UserPromptSubmit"][0]["hooks"][0]
                self.assertEqual(entry["command"], pi.hook_command(project, windows_flag))
                self.assertEqual(entry["timeout"], 10)
                self.assertEqual(entry["onFailure"], "continue")
            expected = pi.hook_command(project, True) if os.name == "nt" else pi.hook_command(project, False)
            self.assertEqual(pi.hook_command(project), expected)

    def test_unsupported_shell_sensitive_paths_refused(self):
        for bad in (r"C:\projects\a%b\script.py", r"C:\projects\a!b\script.py", 'C:\\projects\\a"b\\script.py'):
            with self.subTest(path=bad):
                with self.assertRaises(pi.InstallError):
                    pi._validate_command_path(bad, windows=True)
        for bad in ("/tmp/a\nb/script.py", "/tmp/a\x01b/script.py"):
            with self.subTest(path=repr(bad)):
                with self.assertRaises(pi.InstallError):
                    pi._validate_command_path(bad, windows=False)
        with self.assertRaises(pi.InstallError):
            pi._validate_command_path("relative/script.py", windows=False)
        if os.name == "nt":
            with tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / "project%TEMP%"
                project.mkdir()
                before = snapshot_tree(project)
                with self.assertRaises(pi.InstallError):
                    pi.install_project(project)
                self.assertEqual(snapshot_tree(project), before)

    def test_absolute_command_runs_from_nested_cwd_with_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "Project With Spaces"
            nested = project / "src" / "deep folder"
            nested.mkdir(parents=True)
            pi.install_project(project)
            config = json.loads((project / ".factory" / "hooks.json").read_text(encoding="utf-8"))
            command = config["UserPromptSubmit"][0]["hooks"][0]["command"]
            payload = json.dumps(
                {
                    "hook_event_name": "UserPromptSubmit",
                    "prompt": "Help me plan the launch from these notes.",
                    "has_images": False,
                }
            ).encode("utf-8")
            result = subprocess.run(
                command,
                shell=True,
                cwd=str(nested),
                input=payload,
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout.decode("utf-8"))
            context = data["hookSpecificOutput"]["additionalContext"]
            self.assertIn("bla-bla-bla-workflow-v5.1", context)
            negative = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "What is 2 + 2?"}).encode("utf-8")
            result2 = subprocess.run(
                command,
                shell=True,
                cwd=str(nested),
                input=negative,
                capture_output=True,
                timeout=15,
            )
            self.assertEqual(result2.returncode, 0, result2.stderr)
            self.assertEqual(result2.stdout, b"")

    def test_no_changes_outside_target_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            project = parent / "project"
            project.mkdir()
            sibling = parent / "sibling.txt"
            sibling.write_bytes(b"outside\n")
            other_dir = parent / "other"
            other_dir.mkdir()
            (other_dir / "note.txt").write_bytes(b"keep\n")
            before_parent = snapshot_tree(parent)
            before_package = {rel: (ROOT / rel).read_bytes() for rel in pi.SKILL_FILES}
            before_hook = (ROOT / "hooks" / "bla-bla-bla-prompt.py").read_bytes()
            result = run_cli(["install", "--target", str(project)], cwd=parent)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("status: installed", result.stdout)
            result = run_cli(["check", "--target", str(project)], cwd=parent)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("status: ok", result.stdout)
            result = run_cli(["uninstall", "--target", str(project)], cwd=parent)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("status: uninstalled", result.stdout)
            self.assertEqual(snapshot_tree(parent), before_parent)
            self.assertEqual({rel: (ROOT / rel).read_bytes() for rel in pi.SKILL_FILES}, before_package)
            self.assertEqual((ROOT / "hooks" / "bla-bla-bla-prompt.py").read_bytes(), before_hook)

    def test_cli_requires_explicit_existing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            project = parent / "project"
            project.mkdir()
            before = snapshot_tree(parent)
            result = run_cli(["install"], cwd=parent)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(snapshot_tree(parent), before)
            result = run_cli(["install", "--target", str(parent / "missing")], cwd=parent)
            self.assertEqual(result.returncode, 1)
            self.assertIn("status: error", result.stderr)
            self.assertEqual(snapshot_tree(parent), before)
            file_target = parent / "file.txt"
            file_target.write_text("x", encoding="utf-8")
            before = snapshot_tree(parent)
            result = run_cli(["install", "--target", str(file_target)], cwd=parent)
            self.assertEqual(result.returncode, 1)
            self.assertIn("status: error", result.stderr)
            self.assertEqual(snapshot_tree(parent), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
