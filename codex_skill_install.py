#!/usr/bin/env python3
"""Install one implicitly selectable Codex project skill, without registering hooks."""
import argparse
import json
from pathlib import Path
import stat
import sys

import project_install as package

# Newer Codex CLIs may show only the name and path until the skill is selected.
NAME = "write-plan-review-build-and-recommend-from-sources"
DESCRIPTION = (
    "Use for substantive requests needing judgment, even if the prompt is short or the format fixed. "
    "Draft or improve writing, plan, recommend, compare, research, analyze data, design, build, review, "
    "debug, or turn rough requests and supplied files, images or evidence into finished work. "
    "Also use for explicit prompt-only drafting. Skip greetings, simple lookups, calculations, translation, "
    "sorting, formatting, renames, exact mechanical edits, direct-answer opt-outs, and work owned by a "
    "more specialized skill."
)
SKILL = Path(".agents/skills") / NAME
ENTRY = SKILL / "SKILL.md"
STATE = SKILL / "install.json"
HELPERS = Path(".factory/skills/bla-bla-bla")


def artifacts():
    source, _ = package._load_source()
    # Keep the original core's literal references usable without registering another skill.
    files = {HELPERS / rel: body for rel, body in source.items()
             if rel.startswith(("references/", "scripts/"))}
    header = f"---\nname: {NAME}\ndescription: {DESCRIPTION}\n---\n\n"
    files[ENTRY] = header.encode("utf-8") + source[package.SHARED_CORE_REL]
    return files


def apply(action, target, dry_run=False):
    if target.resolve() == Path.home().resolve():
        raise package.InstallError("refusing to install under the user-wide skills root")
    files = artifacts()
    dirs = sorted({parent for p in files for parent in p.parents if parent != Path(".")},
                  key=lambda p: (len(p.parts), p.as_posix()))
    paths = {rel: package._safe_path(target, rel) for rel in dirs + list(files) + [STATE]}
    for rel in dirs:
        path = paths[rel]
        if path.exists() and (not path.is_dir() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise package.InstallError(f"unsafe installation directory: {rel}")
    state = paths[STATE]
    if state.exists():
        if not state.is_file():
            raise package.InstallError("invalid installation record")
        created = json.loads(state.read_text(encoding="utf8"))
        if not isinstance(created, list) or created != [p.as_posix() for p in dirs if p.as_posix() in created]:
            raise package.InstallError("invalid directory record")
        for rel, body in files.items():
            if not paths[rel].is_file() or paths[rel].read_bytes() != body:
                raise package.InstallError(f"missing or changed file: {rel}; refusing to overwrite or remove")
        if action != "uninstall":
            return "ok" if action == "check" else "already-installed"
        if dry_run:
            return "would-uninstall"
        for rel in reversed(files):
            paths[rel].unlink()
        state.unlink()
        for rel in reversed(created):
            directory = paths[Path(rel)]
            if not any(directory.iterdir()):
                directory.rmdir()
        return "uninstalled"

    if paths[SKILL].exists() or any(paths[rel].exists() for rel in files):
        raise package.InstallError("existing skill or helper files; refusing to replace or merge")
    if action == "check":
        raise package.InstallError("not installed")
    if action == "uninstall":
        return "already-absent"
    if dry_run:
        return "would-install"
    created, written = [], []
    try:
        for rel in dirs:
            if not paths[rel].exists():
                paths[rel].mkdir()
                created.append(rel.as_posix())
        # Expose the skill only after its dependencies and cleanup record exist.
        entry = files.pop(ENTRY)
        files[STATE] = (json.dumps(created) + "\n").encode()
        files[ENTRY] = entry
        for rel, body in files.items():
            with paths[rel].open("xb") as handle:
                written.append(paths[rel])
                handle.write(body)
    except BaseException:
        for path in reversed(written):
            path.unlink()
        for rel in reversed(created):
            paths[Path(rel)].rmdir()
        raise
    return "installed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "check", "uninstall"))
    parser.add_argument("--target", required=True, help="existing project directory")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = apply(args.action, package._resolve_target(args.target), args.dry_run)
    except (OSError, ValueError, package.InstallError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("status:", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
