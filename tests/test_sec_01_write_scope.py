"""SEC-01: path traversal, symlinks and absolute paths. --fix never writes outside the
scanned folders (repositories, Claude Code config dir, Codex home) or the backup cache."""

from __future__ import annotations

import json

LOOSE_SETTINGS = '{\n  "permissions": {"deny": ["Read(./.env)"],},\n}\n'  # trailing commas: a --fix repair
FLAGS = ("--fix", "--no-cli", "--no-history", "--no-scaffold", "--format", "json")


def _codes(proc) -> list[dict]:
    return json.loads(proc.stdout)["findings"]


def test_fix_does_not_write_through_a_symlink_that_leaves_the_repo(sec_box):
    """Expected: the outside file keeps its bytes and the refusal is reported (WRITE_FAILED)."""
    target = sec_box.outside / "settings.json"
    target.write_text(LOOSE_SETTINGS, encoding="utf-8")
    repo = sec_box.make_repo({"README.md": "x\n"})
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").symlink_to(target)

    proc = sec_box.run(str(repo), *FLAGS)

    assert target.read_text(encoding="utf-8") == LOOSE_SETTINGS
    refused = [f for f in _codes(proc) if f["code"] == "WRITE_FAILED"]
    assert refused and "outside the scanned folders" in refused[0]["message"]


def test_fix_still_repairs_through_a_symlink_that_stays_in_the_repo(sec_box):
    """Expected: an in-repo symlink is followed as before (no regression of the scope gate)."""
    repo = sec_box.make_repo({"config/settings.json": LOOSE_SETTINGS})
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.json").symlink_to(repo / "config" / "settings.json")

    sec_box.run(str(repo), *FLAGS)

    json.loads((repo / "config" / "settings.json").read_text(encoding="utf-8"))  # strict JSON now


def test_fix_leaves_every_file_outside_the_scope_untouched(sec_box):
    """Expected: a full --fix --generate run changes nothing outside the repo, the config dir and the cache."""
    (sec_box.outside / "keep.json").write_text(LOOSE_SETTINGS, encoding="utf-8")
    repo = sec_box.make_repo({".claude/settings.json": LOOSE_SETTINGS, "pyproject.toml": "[project]\nname='x'\n"})
    before = sec_box.snapshot(sec_box.outside)

    sec_box.run(str(repo), "--fix", "--generate", "--no-cli", "--no-history", "--format", "json")

    assert sec_box.snapshot(sec_box.outside) == before


def test_apply_refuses_targets_outside_the_roots(linter_module, sec_box):
    """Expected: dot-dot, absolute and symlinked-parent targets are refused, none is created."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    (repo / "link").symlink_to(sec_box.outside, target_is_directory=True)
    rep = m.Report()
    escapes = [repo / ".." / "outside" / "dotdot.txt", sec_box.outside / "abs.txt", repo / "link" / "via-link.txt"]
    for path in escapes:
        rep.new_files[path] = ("x\n", 0o644)

    _, applied, failures = m.apply(rep, roots=[repo])

    assert applied == []
    assert len(failures) == len(escapes)
    assert all("create refused" in why for _, why in failures)
    assert list(sec_box.outside.iterdir()) == []


def test_apply_refuses_a_move_and_a_chmod_outside_the_roots(linter_module, sec_box):
    """Expected: moves and chmods are scope-checked like writes."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    script = sec_box.outside / "hook.sh"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o644)
    rep = m.Report()
    rep.chmods.append(script)
    rep.moves.append((repo / "a.txt", sec_box.outside / "a.txt"))

    _, applied, failures = m.apply(rep, roots=[repo])

    assert applied == []
    assert {why.split(":")[0] for _, why in failures} == {"chmod refused", "move refused"}
    assert script.stat().st_mode & 0o111 == 0
    assert (repo / "a.txt").exists()
