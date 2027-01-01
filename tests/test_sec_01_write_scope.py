"""SEC-01: path traversal, symlinks and absolute paths. --fix never writes outside the
scanned folders (repositories, Claude Code config dir, Codex home) or the backup cache."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from prism_ai_lint.restore_log import RestoreLog
from prism_ai_lint.tui_app import TuiApp
from prism_ai_lint.write_scope import WriteScope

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


# ---- a link of the repository does not lead to the folder of the user (FIXER_POLICY)

USER_FILES = {
    "settings.json": LOOSE_SETTINGS,
    "CLAUDE.md": "# Mine\n",
    "skills/notes/SKILL.md": "---\nname: Notes Of Mine\ndescription: Notes\n---\nText\n",
    "agents/helper.md": "---\nname: Helper Agent\ndescription: Helps\ntools: Read Grep\n---\nText\n",
}


@pytest.fixture
def user_files(sec_box):
    for name, text in USER_FILES.items():
        path = sec_box.cfg / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return sec_box.cfg


@pytest.mark.parametrize("name", ["", "settings.json", "skills", "skills/notes", "skills/notes/SKILL.md", "agents"])
def test_fix_does_not_reach_the_user_folder_through_a_link_of_the_repository(sec_box, user_files, name):
    """Red on base: the config folder was a write root even without --user, so any repository could have it changed."""
    repo = sec_box.make_repo({"README.md": "x\n", "pyproject.toml": "[project]\nname='x'\n"})
    link = repo / ".claude" / name if name else repo / ".claude"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(user_files / name)
    before = sec_box.snapshot(user_files)

    proc = sec_box.run(str(repo), "--fix", "--generate", "--no-cli", "--no-history", "--format", "json")

    assert sec_box.snapshot(user_files) == before
    refused = [f["message"] for f in _codes(proc) if f["code"] == "WRITE_FAILED"]
    assert refused and all("outside the scanned folders" in message for message in refused)  # with --user: a root


@pytest.mark.parametrize("setup", ["config folder", "home", "dotfiles"])
def test_fix_still_repairs_the_folder_of_the_user_in_the_usual_setups(sec_box, user_files, setup):
    """The config folder is scanned itself, belongs to a home that is a repository, or is a link into the dotfiles."""
    scanned = {"config folder": user_files, "home": sec_box.home, "dotfiles": sec_box.home / "dotfiles"}[setup]
    if setup == "dotfiles":
        scanned.mkdir()
        user_files.rename(scanned / "claude")
        user_files.symlink_to(scanned / "claude", target_is_directory=True)

    proc = sec_box.run(str(scanned), "--user", *FLAGS)

    json.loads((user_files / "settings.json").read_text(encoding="utf-8"))  # strict JSON now
    assert not [f for f in _codes(proc) if f["code"] == "WRITE_FAILED"]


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


def test_interactive_proposal_edit_outside_the_roots_is_refused(linter_module, sec_box, monkeypatch):
    """Expected: an -i proposal that would write through a symlink out of the repo raises before any write."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    (repo / "refs").symlink_to(sec_box.outside, target_is_directory=True)
    monkeypatch.setattr(m.state, "write_roots", (repo,))
    restore = RestoreLog(sec_box.home / "restore.sh")

    with pytest.raises(OSError, match="outside the scanned folders"):
        m._apply_proposal_edits({repo / "refs" / "x.md": ("", "x\n")}, restore)

    assert list(sec_box.outside.iterdir()) == []
    assert restore == []


def test_tui_write_outside_the_roots_is_refused(linter_module, sec_box, monkeypatch):
    """Expected: the TUI writer checks the scope before taking a backup or writing."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    target = sec_box.outside / "settings.json"
    target.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(m.state, "write_roots", (repo,))
    restore = RestoreLog(sec_box.home / "restore.sh")
    app = SimpleNamespace(services=SimpleNamespace(ensure_in_scope=m.ensure_in_scope), restore=restore)

    with pytest.raises(OSError):
        TuiApp._write_text(app, target, '{"model": "x"}\n')

    assert target.read_text(encoding="utf-8") == "{}\n"


def test_main_sets_the_write_roots_to_the_scanned_scope(linter_module, sec_box, monkeypatch):
    """Expected: after a run, the interactive scope is the scanned repos plus the config dir and Codex home."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    monkeypatch.setattr(m.state, "write_roots", None)
    monkeypatch.setattr(m.sys, "argv", ["prism-ai-lint", str(repo), "--no-cli", "--no-history", "--format", "json"])
    m.main()
    assert set(m.state.write_roots) == {repo.resolve(), sec_box.cfg, sec_box.home / ".codex"}


def test_a_write_in_its_own_repository_does_not_look_at_the_others(tmp_path, monkeypatch):
    """Red on base: each write resolved every scanned repository, so a run over a fleet was quadratic."""
    repos = [tmp_path / f"r{i}" for i in range(200)]
    for repo in repos:
        repo.mkdir()
    resolved = []
    resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: resolved.append(self) or resolve(self, strict))
    assert WriteScope.refusal(repos[-1] / ".claude" / "settings.json", WriteScope.roots(repos)) is None
    assert len(resolved) <= 2
