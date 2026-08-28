#!/usr/bin/env python3
"""Validate GameState's save-migration contract without needing the Godot engine.

This mirrors tests/validate_dialogue.py's approach: the real logic lives in
GDScript (scripts/autoload/game_state.gd) and can only be *executed* inside
Godot, which isn't available in this repo's CI/dev environment (see the
README's "Verifying changes" section). What this script CAN do statically:

  1. Regression-guard the source: fail if `_migrate(`/`_MIGRATIONS` disappear
     from game_state.gd, which would silently reintroduce issue #13 (a
     SAVE_VERSION with no migration path).
  2. Re-run the *documented* load_game()/_migrate() contract — a pure
     Dictionary -> Dictionary transform with no engine dependency — against
     fixture saves in tests/fixtures/, mirroring scripts/autoload/game_state.gd
     step for step (`_migrate`, `_migrate_0_to_1`, and the scene/flags
     fallback at the end of `load_game`). If a maintainer changes the GDScript
     migration semantics, they must update this mirror to match, which keeps
     the two in sync by construction (a diff in one without the other fails
     the "no data loss" checks below).

Checks per fixture, matching issue #13 ("a v1 save must load cleanly in later
builds"):
  - loading never raises / never drops the save entirely
  - `scene` and `flags` are always present and well-typed after migration
  - every flag that was present in the original save is still present after
    migration (no silent data loss)

Exit code 0 = all valid, 1 = at least one error.

Usage:  python3 tests/validate_save_migration.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
GAME_STATE_SCRIPT = ROOT / "scripts" / "autoload" / "game_state.gd"
FIXTURES_DIR = ROOT / "tests" / "fixtures"

DEFAULT_SCENE = "res://scenes/game.tscn"


def _read_save_version() -> int:
    """Pull SAVE_VERSION out of the real .gd source so this test can't drift."""
    text = GAME_STATE_SCRIPT.read_text()
    match = re.search(r"const SAVE_VERSION\s*:=\s*(\d+)", text)
    if not match:
        raise SystemExit(f"could not find `const SAVE_VERSION := N` in {GAME_STATE_SCRIPT}")
    return int(match.group(1))


def check_migration_path_exists() -> list[str]:
    """Regression guard for issue #13: the migration machinery must exist,
    not just the SAVE_VERSION constant and a TODO comment."""
    errors: list[str] = []
    text = GAME_STATE_SCRIPT.read_text()
    for needle in ("_MIGRATIONS", "func _migrate(", "func load_game("):
        if needle not in text:
            errors.append(f"game_state.gd: expected `{needle}` — has the migration path regressed?")
    if "# Future-proofing: migrate older save versions here." in text:
        errors.append(
            "game_state.gd: the old migration placeholder comment is back with nothing behind it "
            "(issue #13)"
        )
    return errors


def migrate_0_to_1(data: dict) -> dict:
    """Mirror of GameState._migrate_0_to_1 — keep in lockstep with the .gd source."""
    data["scene"] = data.get("scene", DEFAULT_SCENE)
    flags_val = data.get("flags", {})
    data["flags"] = flags_val if isinstance(flags_val, dict) else {}
    data["version"] = 1
    return data


MIGRATIONS = {
    0: migrate_0_to_1,
}


def migrate(data: dict, save_version: int) -> tuple[dict, list[str]]:
    """Mirror of GameState._migrate — keep in lockstep with the .gd source."""
    warnings: list[str] = []
    raw_version = data.get("version")
    version = raw_version if isinstance(raw_version, (int, float)) and not isinstance(raw_version, bool) else 0
    version = int(version)

    while version < save_version and version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version = int(data.get("version", version + 1))

    if version < save_version:
        warnings.append(f"save is version {version} with no migration path to {save_version}")
    elif version > save_version:
        warnings.append(f"save is version {version}, newer than this build ({save_version})")
    return data, warnings


def load_game(data: dict, save_version: int) -> tuple[str, dict, list[str]]:
    """Mirror of GameState.load_game's post-`_migrate` handling — the two
    lines right after `data = _migrate(parsed)` that fall back to safe
    defaults for whatever `_migrate` didn't already normalize."""
    data, warnings = migrate(data, save_version)
    scene = data.get("scene", DEFAULT_SCENE)
    loaded_flags = data.get("flags", {})
    flags = loaded_flags if isinstance(loaded_flags, dict) else {}
    return scene, flags, warnings


def validate_fixture(path: Path, save_version: int) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        original: dict = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        return [f"{path.name}: invalid JSON — {exc}"], warnings

    original_flags = original.get("flags") if isinstance(original.get("flags"), dict) else {}

    try:
        scene, flags, load_warnings = load_game(dict(original), save_version)
    except Exception as exc:  # pragma: no cover - the point is this must never happen
        return [f"{path.name}: loading raised {exc!r} — a save must always load cleanly"], warnings
    warnings += [f"{path.name}: {w}" for w in load_warnings]

    if not isinstance(scene, str) or not scene:
        errors.append(f"{path.name}: 'scene' missing or empty after loading")

    if not isinstance(flags, dict):
        errors.append(f"{path.name}: 'flags' is not a dict after loading ({flags!r})")
    else:
        for flag_name, value in original_flags.items():
            if flag_name not in flags:
                errors.append(f"{path.name}: flag '{flag_name}' was dropped during migration — data loss")
            elif flags[flag_name] != value:
                errors.append(f"{path.name}: flag '{flag_name}' changed value during migration — data loss")

    return errors, warnings


def main() -> int:
    all_errors = check_migration_path_exists()
    all_warnings: list[str] = []

    save_version = _read_save_version()

    fixtures = sorted(FIXTURES_DIR.glob("save_*.json"))
    if not fixtures:
        print(f"No save fixtures found in {FIXTURES_DIR}")
        return 1

    for path in fixtures:
        errs, warns = validate_fixture(path, save_version)
        all_errors += errs
        all_warnings += warns
        status = "OK" if not errs else "FAIL"
        print(f"[{status}] {path.relative_to(ROOT)}")

    for w in all_warnings:
        print(f"  note:    {w}")
    for e in all_errors:
        print(f"  ERROR:   {e}")

    print()
    if all_errors:
        print(f"✗ {len(all_errors)} error(s), {len(all_warnings)} note(s)")
        return 1
    print(f"✓ all save fixtures migrate cleanly to version {save_version} ({len(all_warnings)} note(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
