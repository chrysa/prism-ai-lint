"""restore_trash: empty, partial, missing and normal sessions."""

from __future__ import annotations

import pytest


def _trash_base(env):
    return env.home / ".cache" / "prism-ai-lint" / "trash"


def test_missing_target_returns_1(env, linter_module, capsys):
    rc = linter_module.restore_trash(str(env.home / "nope" / "does-not-exist"))
    assert rc == 1
    assert "introuvable" in capsys.readouterr().out


def test_no_sessions_ok(env, linter_module, capsys):
    rc = linter_module.restore_trash(None)
    assert rc == 0
    assert "Aucune session" in capsys.readouterr().out


def test_empty_session_noticed(env, linter_module, capsys):
    sess = _trash_base(env) / "20260101T000000"
    sess.mkdir(parents=True)
    (sess / "restore.sh").write_text("#!/bin/sh\n")
    rc = linter_module.restore_trash(str(sess))
    assert rc == 0
    assert "vide" in capsys.readouterr().out


def test_normal_restore_moves_file_back(env, linter_module, capsys):
    # a trashed file recorded relative to '/'
    original = env.home / "restore-me.txt"
    sess = _trash_base(env) / "20260102T000000"
    stored = sess / str(original.resolve()).lstrip("/")
    stored.parent.mkdir(parents=True)
    stored.write_text("content")
    rc = linter_module.restore_trash(str(sess))
    assert rc == 0
    assert original.exists() and original.read_text() == "content"
    assert "restauré" in capsys.readouterr().out


@pytest.mark.parametrize(("live", "code", "said"), [("trashed", 0, "déjà présent"), ("live", 1, "1 échec")])
def test_partial_restore_keeps_what_is_there(env, linter_module, capsys, live, code, said):
    """Another text at the place means that the trashed file did not go back: 1, as docs/tui.md says."""
    original = env.home / "already-there.txt"
    original.write_text(live)
    sess = _trash_base(env) / "20260103T000000"
    stored = sess / str(original.resolve()).lstrip("/")
    stored.parent.mkdir(parents=True)
    stored.write_text("trashed")
    assert linter_module.restore_trash(str(sess)) == code
    assert original.read_text() == live
    assert stored.read_text() == "trashed"
    assert said in capsys.readouterr().out


def test_a_link_and_a_script_named_like_ours_come_back(env, linter_module):
    skills = env.home / "proj" / ".claude" / "skills"
    sess = _trash_base(env) / "20260104T000000"
    stored = sess / str(skills.resolve()).lstrip("/")
    (stored / "backup").mkdir(parents=True)
    (stored / "backup" / "restore.sh").write_text("a script of the skill\n")
    (stored / "linked").symlink_to(env.home, target_is_directory=True)
    (sess / "restore.sh").write_text("#!/bin/sh\n")
    assert linter_module.restore_trash(str(sess)) == 0
    assert (skills / "backup" / "restore.sh").read_text() == "a script of the skill\n"
    assert (skills / "linked").readlink() == env.home
