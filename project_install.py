#!/usr/bin/env python3
"""Project-level hook installer for the bla-bla-bla Droid skill.

Stdlib only. Operates only on the explicit --target project directory.
Installs the skill under .factory/skills/bla-bla-bla/ (including the shared
workflow core), the UserPromptSubmit hook under .factory/hooks/bla-bla-bla-prompt.py,
and a project-level .factory/hooks.json registering only that hook. Refuses to
install if SKILL.md or the hook drift from core/workflow.md. No network,
environment inspection, telemetry, global settings, or automatic execution on
clone.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_NAME = "bla-bla-bla-hook"
SKILL_NAME = "bla-bla-bla"
SKILL_FILES: Tuple[str, ...] = (
    "SKILL.md",
    "core/workflow.md",
    "references/context.md",
    "scripts/context_search.py",
    "scripts/validate_evidence.py",
    "tests/test_context_search.py",
)
SHARED_CORE_REL = "core/workflow.md"
SHARED_CORE_BEGIN = "<!-- BEGIN SHARED CORE -->"
SHARED_CORE_END = "<!-- END SHARED CORE -->"
HOOK_SOURCE_REL = Path("hooks") / "bla-bla-bla-prompt.py"
HOOK_REL = Path(".factory") / "hooks" / "bla-bla-bla-prompt.py"
HOOKS_JSON_REL = Path(".factory") / "hooks.json"
STATE_REL = Path(".factory") / "bla-bla-bla-hook.json"
HOOK_TIMEOUT = 10
STATE_SCHEMA = 1
_HEX_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class InstallError(Exception):
    """A safe, user-facing installer error."""


def _posix_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def _validate_command_path(value: str, windows: Optional[bool] = None) -> None:
    if windows is None:
        windows = os.name == "nt"
    if not value or not os.path.isabs(value):
        raise InstallError("hook command path must be absolute: %r" % value)
    for char in value:
        if ord(char) < 32 or ord(char) == 127:
            raise InstallError("unsupported control character in hook command path")
    if windows:
        for bad in ('"', '%', '!'):
            if bad in value:
                raise InstallError("unsupported shell-sensitive character %r in Windows hook command path" % bad)


def _python_executable() -> str:
    exe = sys.executable
    if not exe:
        raise InstallError("cannot determine an absolute Python interpreter path for the hook")
    exe = os.path.abspath(exe)
    if not os.path.isabs(exe) or not os.path.isfile(exe):
        raise InstallError("Python interpreter path is not an existing absolute file: %s" % exe)
    return exe


def hook_command(target: Path, windows: Optional[bool] = None) -> str:
    python_exe = _python_executable()
    script = os.path.abspath(str(Path(target) / HOOK_REL))
    if windows is None:
        windows = os.name == "nt"
    _validate_command_path(python_exe, windows)
    _validate_command_path(script, windows)
    if windows:
        return '"%s" "%s"' % (python_exe, script)
    return _posix_quote(python_exe) + " " + _posix_quote(script)


def hooks_json_bytes(target: Path, windows: Optional[bool] = None) -> bytes:
    config = {
        "UserPromptSubmit": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": hook_command(target, windows),
                        "timeout": HOOK_TIMEOUT,
                        "onFailure": "continue",
                    }
                ]
            }
        ]
    }
    return (json.dumps(config, indent=2) + "\n").encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rel(path: Path, target: Path) -> str:
    return path.relative_to(target).as_posix()


def _resolve_target(raw: str) -> Path:
    target = Path(raw)
    if not target.exists():
        raise InstallError("target directory does not exist: %s" % raw)
    if not target.is_dir():
        raise InstallError("target is not a directory: %s" % raw)
    return target.resolve()


def _safe_path(target: Path, rel: Path) -> Path:
    if rel.is_absolute() or not rel.parts or any(part in ("", ".", "..") for part in rel.parts):
        raise InstallError("unsafe relative path: %s" % rel)
    cur = target
    for part in rel.parts:
        cur = cur / part
        if os.path.islink(cur):
            raise InstallError("refusing to follow symlink inside target: %s" % _rel(cur, target))
    return cur


def _skill_embedded_core(skill_bytes: bytes) -> bytes:
    try:
        text = skill_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise InstallError("SKILL.md is not valid UTF-8")
    if text.count(SHARED_CORE_BEGIN) != 1 or text.count(SHARED_CORE_END) != 1:
        raise InstallError("SKILL.md must contain exactly one shared core block")
    start_tag = SHARED_CORE_BEGIN + "\n"
    if start_tag not in text:
        raise InstallError("SKILL.md shared core start marker is malformed")
    start = text.index(start_tag) + len(start_tag)
    end = text.index(SHARED_CORE_END)
    if end <= start:
        raise InstallError("SKILL.md shared core markers are out of order")
    try:
        return text[start:end].encode("utf-8")
    except UnicodeEncodeError:
        raise InstallError("SKILL.md shared core is not valid UTF-8")


def _hook_constants(hook_bytes: bytes) -> Dict[str, Any]:
    try:
        tree = ast.parse(hook_bytes.decode("utf-8"))
    except (UnicodeDecodeError, SyntaxError):
        raise InstallError("hook script is not valid UTF-8 Python")
    wanted = {"WORKFLOW_VERSION", "WORKFLOW_CORE_SHA256", "WORKFLOW_CONTEXT"}
    values: Dict[str, Any] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in wanted:
            continue
        if target.id in values:
            raise InstallError("hook script defines %s more than once" % target.id)
        try:
            values[target.id] = ast.literal_eval(node.value)
        except (ValueError, TypeError, SyntaxError):
            raise InstallError("hook %s must be a static literal" % target.id)
    for name in sorted(wanted):
        if name not in values or not isinstance(values[name], str):
            raise InstallError("hook script is missing static %s" % name)
    return values


def _verify_shared_core(source: Dict[str, bytes], hook_bytes: bytes) -> None:
    core_bytes = source[SHARED_CORE_REL]
    try:
        core_text = core_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise InstallError("shared core is not valid UTF-8")
    match = re.match(r"^\[Workflow: ([A-Za-z0-9._-]+)\]\n", core_text)
    if not match:
        raise InstallError("shared core is missing a valid workflow version header")
    version = match.group(1)
    if _skill_embedded_core(source["SKILL.md"]) != core_bytes:
        raise InstallError("SKILL.md shared core is out of sync with core/workflow.md")
    hook = _hook_constants(hook_bytes)
    if hook["WORKFLOW_VERSION"] != version:
        raise InstallError("hook WORKFLOW_VERSION is out of sync with the shared core")
    if hook["WORKFLOW_CORE_SHA256"] != _sha(core_bytes):
        raise InstallError("hook WORKFLOW_CORE_SHA256 is out of sync with the shared core")
    if hook["WORKFLOW_CONTEXT"] != core_text:
        raise InstallError("hook WORKFLOW_CONTEXT is out of sync with the shared core")


def _load_source() -> Tuple[Dict[str, bytes], bytes]:
    source: Dict[str, bytes] = {}
    for rel in SKILL_FILES:
        path = SCRIPT_DIR / Path(rel)
        if path.is_symlink() or not path.is_file():
            raise InstallError("package is missing skill file: %s" % rel)
        try:
            source[rel] = path.read_bytes()
        except OSError as exc:
            raise InstallError("cannot read package skill file %s: %s" % (rel, exc))
    hook_path = SCRIPT_DIR / HOOK_SOURCE_REL
    if hook_path.is_symlink() or not hook_path.is_file():
        raise InstallError("package is missing hook script: %s" % HOOK_SOURCE_REL.as_posix())
    try:
        hook_bytes = hook_path.read_bytes()
    except OSError as exc:
        raise InstallError("cannot read package hook script: %s" % exc)
    _verify_shared_core(source, hook_bytes)
    return source, hook_bytes


def _manifest(source: Dict[str, bytes]) -> Dict[str, str]:
    return {rel: _sha(source[rel]) for rel in SKILL_FILES}


def _validate_state(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise InstallError("state file is not a JSON object")
    if data.get("schema") != STATE_SCHEMA:
        raise InstallError("unsupported state schema")
    if data.get("package") != PACKAGE_NAME or data.get("skill") != SKILL_NAME:
        raise InstallError("state file belongs to a different package or skill")
    if data.get("hook_event") != "UserPromptSubmit":
        raise InstallError("state hook event is invalid")
    files = data.get("skill_files")
    if not isinstance(files, dict) or set(files) != set(SKILL_FILES):
        raise InstallError("state skill manifest is invalid")
    for rel, digest in files.items():
        if not isinstance(digest, str) or not _HEX_SHA_RE.match(digest):
            raise InstallError("state skill manifest has an invalid hash for %s" % rel)
    hook = data.get("hook_script")
    if not isinstance(hook, dict) or hook.get("path") != HOOK_REL.as_posix():
        raise InstallError("state hook metadata is invalid")
    if not isinstance(hook.get("sha256"), str) or not _HEX_SHA_RE.match(hook["sha256"]):
        raise InstallError("state hook hash is invalid")
    hooks_json = data.get("hooks_json")
    if not isinstance(hooks_json, dict) or hooks_json.get("path") != HOOKS_JSON_REL.as_posix():
        raise InstallError("state hooks.json metadata is invalid")
    if not isinstance(hooks_json.get("sha256"), str) or not _HEX_SHA_RE.match(hooks_json["sha256"]):
        raise InstallError("state hooks.json hash is invalid")
    created = data.get("created_dirs")
    if not isinstance(created, list) or any(not isinstance(item, str) for item in created):
        raise InstallError("state created_dirs is invalid")
    if len(set(created)) != len(created):
        raise InstallError("state created_dirs contains duplicates")
    for item in created:
        rel = Path(item)
        if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts) or rel.parts[0] != ".factory":
            raise InstallError("state created_dirs contains an unsafe path")
    return data


def _read_state(state_path: Path) -> Dict[str, Any]:
    if not state_path.is_file() or state_path.is_symlink():
        raise InstallError("installer state file is missing or invalid")
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise InstallError("installer state file is unreadable or invalid JSON")
    return _validate_state(data)


def _verify_skill_dir(target: Path, manifest: Dict[str, str]) -> Path:
    skill_dir = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME)
    if not skill_dir.is_dir() or skill_dir.is_symlink():
        raise InstallError("installed skill directory is missing: %s" % (Path(".factory") / "skills" / SKILL_NAME).as_posix())
    expected_dirs = {Path(rel).parent.as_posix() for rel in SKILL_FILES if Path(rel).parent != Path(".")}
    actual_files = set()
    actual_dirs = set()
    for path in skill_dir.rglob("*"):
        if os.path.islink(path):
            raise InstallError("refusing symlink in installed skill directory")
        if path.is_dir():
            actual_dirs.add(path.relative_to(skill_dir).as_posix())
        elif path.is_file():
            actual_files.add(path.relative_to(skill_dir).as_posix())
        else:
            raise InstallError("unexpected entry in installed skill directory")
    if actual_files != set(SKILL_FILES) or actual_dirs != expected_dirs:
        raise InstallError("installed skill directory does not match manifest")
    for rel in SKILL_FILES:
        try:
            digest = _sha((skill_dir / Path(rel)).read_bytes())
        except OSError as exc:
            raise InstallError("cannot read installed file %s: %s" % (rel, exc))
        if digest != manifest[rel]:
            raise InstallError("installed file hash mismatch: %s" % rel)
    return skill_dir


def _verify_hook_script(target: Path, expected_sha: str) -> Path:
    path = _safe_path(target, HOOK_REL)
    if not path.is_file() or path.is_symlink():
        raise InstallError("installed hook script is missing: %s" % HOOK_REL.as_posix())
    try:
        digest = _sha(path.read_bytes())
    except OSError as exc:
        raise InstallError("cannot read installed hook script: %s" % exc)
    if digest != expected_sha:
        raise InstallError("installed hook script hash mismatch")
    return path


def _validate_hooks_config(data: Any) -> None:
    if not isinstance(data, dict) or set(data.keys()) != {"UserPromptSubmit"}:
        raise InstallError("hooks.json must contain only the UserPromptSubmit event")
    groups = data.get("UserPromptSubmit")
    if not isinstance(groups, list) or len(groups) != 1:
        raise InstallError("hooks.json must contain exactly one UserPromptSubmit group")
    group = groups[0]
    if not isinstance(group, dict) or set(group.keys()) != {"hooks"}:
        raise InstallError("hooks.json group shape is invalid")
    hooks = group.get("hooks")
    if not isinstance(hooks, list) or len(hooks) != 1:
        raise InstallError("hooks.json must contain exactly one hook command")
    hook = hooks[0]
    if not isinstance(hook, dict):
        raise InstallError("hooks.json hook entry is invalid")
    if hook.get("type") != "command" or hook.get("timeout") != HOOK_TIMEOUT:
        raise InstallError("hooks.json hook type or timeout is invalid")
    if hook.get("onFailure") != "continue":
        raise InstallError("hooks.json hook failure policy is invalid")
    command = hook.get("command")
    if not isinstance(command, str) or "bla-bla-bla-prompt.py" not in command:
        raise InstallError("hooks.json hook command is invalid")


def _verify_hooks_json(target: Path, expected_sha: str, require_current_command: bool = True) -> Path:
    path = _safe_path(target, HOOKS_JSON_REL)
    if not path.is_file() or path.is_symlink():
        raise InstallError("project hooks.json is missing: %s" % HOOKS_JSON_REL.as_posix())
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InstallError("cannot read project hooks.json: %s" % exc)
    if _sha(raw) != expected_sha:
        raise InstallError("project hooks.json hash mismatch")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InstallError("project hooks.json is not valid JSON")
    _validate_hooks_config(data)
    if require_current_command:
        command = data["UserPromptSubmit"][0]["hooks"][0]["command"]
        if command != hook_command(target):
            raise InstallError("project hooks.json command does not match the installed hook path")
    return path


def _atomic_write(path: Path, data: bytes, mode: Optional[int] = None) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".bla-bla-bla-tmp-", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(str(tmp), str(path))
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _restore_file(path: Path, data: bytes, mode: int) -> None:
    _atomic_write(path, data, mode=mode)


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _build_state(manifest: Dict[str, str], hook_bytes: bytes, hooks_bytes: bytes, created_dirs: List[str]) -> Dict[str, Any]:
    return {
        "schema": STATE_SCHEMA,
        "package": PACKAGE_NAME,
        "skill": SKILL_NAME,
        "hook_event": "UserPromptSubmit",
        "skill_files": manifest,
        "hook_script": {"path": HOOK_REL.as_posix(), "sha256": _sha(hook_bytes)},
        "hooks_json": {"path": HOOKS_JSON_REL.as_posix(), "sha256": _sha(hooks_bytes)},
        "created_dirs": created_dirs,
    }


def _state_bytes(state: Dict[str, Any]) -> bytes:
    return (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _apply_install(
    target: Path,
    source: Dict[str, bytes],
    hook_bytes: bytes,
    hooks_bytes: bytes,
    state_bytes: bytes,
    created_dirs: List[str],
) -> None:
    undo: List[Any] = []
    try:
        for rel in created_dirs:
            path = _safe_path(target, Path(rel))
            if not path.exists():
                os.mkdir(path)
                undo.append(lambda p=path: os.rmdir(p) if p.is_dir() and not any(p.iterdir()) else None)
        for rel in SKILL_FILES:
            path = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME / Path(rel))
            _atomic_write(path, source[rel])
            undo.append(lambda p=path: _remove_if_exists(p))
        hook_target = _safe_path(target, HOOK_REL)
        _atomic_write(hook_target, hook_bytes)
        undo.append(lambda: _remove_if_exists(hook_target))
        hooks_json_path = _safe_path(target, HOOKS_JSON_REL)
        _atomic_write(hooks_json_path, hooks_bytes)
        undo.append(lambda: _remove_if_exists(hooks_json_path))
        state_path = _safe_path(target, STATE_REL)
        _atomic_write(state_path, state_bytes)
        undo.append(lambda: _remove_if_exists(state_path))
    except Exception:
        for action in reversed(undo):
            try:
                action()
            except Exception:
                pass
        raise


def install_project(target: Path, dry_run: bool = False) -> Tuple[Dict[str, Any], int]:
    source, hook_bytes = _load_source()
    manifest = _manifest(source)
    hooks_bytes = hooks_json_bytes(target)
    state_path = _safe_path(target, STATE_REL)

    if state_path.exists() or state_path.is_symlink():
        state = _read_state(state_path)
        if state["skill_files"] != manifest or state["hook_script"]["sha256"] != _sha(hook_bytes) or state["hooks_json"]["sha256"] != _sha(hooks_bytes):
            raise InstallError("existing installation has different files; uninstall it first")
        try:
            _verify_skill_dir(target, state["skill_files"])
            _verify_hook_script(target, state["hook_script"]["sha256"])
            _verify_hooks_json(target, state["hooks_json"]["sha256"])
        except InstallError as exc:
            raise InstallError("existing installation conflicts with this install: %s" % exc)
        return {
            "status": "already-installed",
            "target": str(target),
            "skill_dir": (Path(".factory") / "skills" / SKILL_NAME).as_posix(),
            "hook": HOOK_REL.as_posix(),
            "hooks_json": "unchanged",
            "dry_run": str(dry_run).lower(),
        }, 0

    skill_dir = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME)
    hook_target = _safe_path(target, HOOK_REL)
    hooks_json_path = _safe_path(target, HOOKS_JSON_REL)
    if skill_dir.exists() or skill_dir.is_symlink():
        raise InstallError("skill directory already exists: %s" % (Path(".factory") / "skills" / SKILL_NAME).as_posix())
    if hook_target.exists() or hook_target.is_symlink():
        raise InstallError("hook script already exists: %s" % HOOK_REL.as_posix())
    if hooks_json_path.exists() or hooks_json_path.is_symlink():
        raise InstallError("project .factory/hooks.json already exists; refusing to overwrite or merge it")

    for rel in (Path(".factory"), Path(".factory/skills"), Path(".factory/hooks")):
        path = _safe_path(target, rel)
        if path.exists() and not path.is_dir():
            raise InstallError("path exists and is not a directory: %s" % rel.as_posix())

    created_dirs: List[str] = []
    planned_dirs = [
        Path(".factory"),
        Path(".factory/skills"),
        Path(".factory/hooks"),
        Path(".factory") / "skills" / SKILL_NAME,
        Path(".factory") / "skills" / SKILL_NAME / "core",
        Path(".factory") / "skills" / SKILL_NAME / "references",
        Path(".factory") / "skills" / SKILL_NAME / "scripts",
        Path(".factory") / "skills" / SKILL_NAME / "tests",
    ]
    for rel in planned_dirs:
        path = _safe_path(target, rel)
        if not path.exists():
            created_dirs.append(rel.as_posix())
        elif not path.is_dir():
            raise InstallError("path exists and is not a directory: %s" % rel.as_posix())

    state = _build_state(manifest, hook_bytes, hooks_bytes, created_dirs)
    encoded_state = _state_bytes(state)

    if dry_run:
        return {
            "status": "would-install",
            "target": str(target),
            "skill_dir": (Path(".factory") / "skills" / SKILL_NAME).as_posix(),
            "hook": HOOK_REL.as_posix(),
            "hooks_json": "would-create",
            "files": str(len(SKILL_FILES)),
            "dry_run": "true",
        }, 0

    _apply_install(target, source, hook_bytes, hooks_bytes, encoded_state, created_dirs)
    return {
        "status": "installed",
        "target": str(target),
        "skill_dir": (Path(".factory") / "skills" / SKILL_NAME).as_posix(),
        "hook": HOOK_REL.as_posix(),
        "hooks_json": "created",
        "files": str(len(SKILL_FILES)),
        "dry_run": "false",
    }, 0


def _hooks_json_mentions_managed_hook(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    try:
        return b"bla-bla-bla-prompt.py" in path.read_bytes()
    except OSError:
        return False


def check_project(target: Path) -> Tuple[Dict[str, Any], int]:
    state_path = _safe_path(target, STATE_REL)
    skill_dir = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME)
    hook_target = _safe_path(target, HOOK_REL)
    hooks_json_path = _safe_path(target, HOOKS_JSON_REL)

    if not state_path.exists() and not state_path.is_symlink():
        if skill_dir.exists() or hook_target.exists() or _hooks_json_mentions_managed_hook(hooks_json_path):
            raise InstallError("managed files exist without installer state; refusing to guess")
        return {"status": "not-installed", "target": str(target)}, 1

    state = _read_state(state_path)
    _verify_skill_dir(target, state["skill_files"])
    _verify_hook_script(target, state["hook_script"]["sha256"])
    _verify_hooks_json(target, state["hooks_json"]["sha256"])
    return {
        "status": "ok",
        "target": str(target),
        "skill_dir": (Path(".factory") / "skills" / SKILL_NAME).as_posix(),
        "hook": HOOK_REL.as_posix(),
        "hooks_json": "managed",
        "hook_event": "UserPromptSubmit",
        "files_verified": str(len(SKILL_FILES)),
    }, 0


def uninstall_project(target: Path, dry_run: bool = False) -> Tuple[Dict[str, Any], int]:
    state_path = _safe_path(target, STATE_REL)
    skill_dir = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME)
    hook_target = _safe_path(target, HOOK_REL)
    hooks_json_path = _safe_path(target, HOOKS_JSON_REL)

    if not state_path.exists() and not state_path.is_symlink():
        if skill_dir.exists() or hook_target.exists() or _hooks_json_mentions_managed_hook(hooks_json_path):
            raise InstallError("managed files exist without installer state; refusing to modify target")
        return {"status": "already-absent", "target": str(target), "dry_run": str(dry_run).lower()}, 0

    state = _read_state(state_path)
    _verify_skill_dir(target, state["skill_files"])
    _verify_hook_script(target, state["hook_script"]["sha256"])
    _verify_hooks_json(target, state["hooks_json"]["sha256"], require_current_command=False)

    created_dirs: List[Path] = []
    for item in state["created_dirs"]:
        path = _safe_path(target, Path(item))
        if path.exists() and not path.is_dir():
            raise InstallError("state-created path is not a directory: %s" % item)
        created_dirs.append(path)
    expected_dirs = [
        skill_dir / "core",
        skill_dir / "references",
        skill_dir / "scripts",
        skill_dir / "tests",
        skill_dir,
        _safe_path(target, Path(".factory/hooks")),
    ]

    if dry_run:
        return {
            "status": "would-uninstall",
            "target": str(target),
            "skill_dir": "would-remove",
            "hook": "would-remove",
            "hooks_json": "would-remove",
            "dry_run": "true",
        }, 0

    state_raw = state_path.read_bytes()
    state_mode = stat.S_IMODE(state_path.stat().st_mode)
    hooks_raw = hooks_json_path.read_bytes()
    hooks_mode = stat.S_IMODE(hooks_json_path.stat().st_mode)
    hook_raw = hook_target.read_bytes()
    hook_mode = stat.S_IMODE(hook_target.stat().st_mode)
    undo: List[Any] = []
    try:
        hooks_json_path.unlink()
        undo.append(lambda p=hooks_json_path, d=hooks_raw, m=hooks_mode: _restore_file(p, d, m))
        hook_target.unlink()
        undo.append(lambda p=hook_target, d=hook_raw, m=hook_mode: _restore_file(p, d, m))
        for rel in reversed(SKILL_FILES):
            path = _safe_path(target, Path(".factory") / "skills" / SKILL_NAME / Path(rel))
            data = path.read_bytes()
            mode = stat.S_IMODE(path.stat().st_mode)
            path.unlink()
            undo.append(lambda p=path, d=data, m=mode: _restore_file(p, d, m))
        state_path.unlink()
        undo.append(lambda p=state_path, d=state_raw, m=state_mode: _restore_file(p, d, m))
        dirs_to_remove = expected_dirs + list(reversed(created_dirs))
        seen = set()
        for path in dirs_to_remove:
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            if path.is_dir() and not os.path.islink(path):
                try:
                    os.rmdir(path)
                    undo.append(lambda p=path: p.mkdir())
                except OSError:
                    pass
    except Exception:
        for action in reversed(undo):
            try:
                action()
            except Exception:
                pass
        raise

    return {
        "status": "uninstalled",
        "target": str(target),
        "skill_dir": "removed",
        "hook": "removed",
        "hooks_json": "removed",
        "dry_run": "false",
    }, 0


def _emit(result: Dict[str, Any]) -> None:
    for key, value in result.items():
        print("%s: %s" % (key, value))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install, check, or uninstall the bla-bla-bla project hook and skill in an explicit project directory."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "check", "uninstall"):
        sub_parser = sub.add_parser(name)
        sub_parser.add_argument("--target", required=True, help="existing project directory")
        if name in ("install", "uninstall"):
            sub_parser.add_argument("--dry-run", action="store_true", help="report planned changes without writing")
        else:
            sub_parser.add_argument("--dry-run", action="store_true", help="no-op; check is already read-only")
    args = parser.parse_args(argv)
    try:
        target = _resolve_target(args.target)
        if args.command == "install":
            result, code = install_project(target, dry_run=args.dry_run)
        elif args.command == "check":
            result, code = check_project(target)
        else:
            result, code = uninstall_project(target, dry_run=args.dry_run)
    except InstallError as exc:
        print("status: error", file=sys.stderr)
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("status: error", file=sys.stderr)
        print("error: filesystem error: %s" % exc, file=sys.stderr)
        return 1
    _emit(result)
    return code


if __name__ == "__main__":
    sys.exit(main())
