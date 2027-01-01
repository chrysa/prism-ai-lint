"""FixApplier: every kind of write, and a reported failure instead of a crash."""

from __future__ import annotations

import os

import pytest

from prism_ai_lint.fix_applier import FixApplier
from prism_ai_lint.report import Report
from prism_ai_lint.whole_file import WholeFile


@pytest.fixture
def repo(sec_box):
    return sec_box.make_repo({"a.json": "{}\n", "run.sh": "#!/bin/sh\n"})


def _run(rep, repo):
    changes = []
    return (*FixApplier(rep, [repo], changes).run(), changes)


def test_every_operation(repo):
    rep = Report()
    rep.edit(repo / "a.json", "{}\n", '{"a": 1}\n')
    rep.new_files[repo / "sub" / "new.md"] = ("x\n", 0o644)
    rep.chmods.append(repo / "run.sh")
    rep.moves.append((repo / "run.sh", repo / "bin" / "run.sh"))

    where, applied, failures, changes = _run(rep, repo)

    assert (repo / "bin" / "run.sh").is_file() and (repo / "sub" / "new.md").read_text() == "x\n"
    assert [c[0] for c in changes] == [str(repo / "a.json"), str(repo / "sub" / "new.md")]
    assert (where / str((repo / "a.json").resolve()).lstrip("/")).read_text() == "{}\n"
    assert len(applied) == 3
    assert [f[1].split(":")[0] for f in failures] == ["chmod failed"]  # the script moved first


def test_nothing_to_do_makes_no_backup(repo):
    assert _run(Report(), repo) == (None, [], [], [])


def test_move_never_overwrites(repo):
    rep = Report()
    rep.moves.append((repo / "run.sh", repo / "a.json"))
    _, applied, failures, _ = _run(rep, repo)
    assert applied == [] and "already exists" in failures[0][1]
    assert (repo / "a.json").read_text() == "{}\n"


def test_new_file_that_appeared_is_left_to_the_next_pass(repo):
    rep = Report()
    rep.new_files[repo / "a.json"] = ("other\n", 0o644)
    assert _run(rep, repo)[1:3] == ([], [])
    assert (repo / "a.json").read_text() == "{}\n"


def test_a_write_that_does_not_persist_is_a_failure(repo, monkeypatch):
    rep = Report()
    rep.edit(repo / "a.json", "{}\n", '{"a": 1}\n')
    monkeypatch.setattr(WholeFile, "rewrite", lambda *args: None)
    _, applied, failures, changes = _run(rep, repo)
    assert applied == [] and changes == [] and "not persisted" in failures[0][1]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_an_unreadable_target_is_refused(repo):
    os.mkfifo(repo / "pipe")
    rep = Report()
    rep.edits[repo / "pipe"] = ("", "x")
    applier = FixApplier(rep, [repo], [])
    applier._edits()
    assert applier.applied == [] and "can not be read back" in applier.failures[0][1]


def test_paths_outside_the_roots_are_refused(repo, sec_box):
    rep = Report()
    rep.new_files[sec_box.outside / "x"] = ("x", 0o644)
    rep.chmods.append(sec_box.outside)
    _, applied, failures, _ = _run(rep, repo)
    assert applied == [] and len(failures) == 2
    assert not (sec_box.outside / "x").exists()


def test_a_link_out_of_the_roots_is_not_even_backed_up(repo, sec_box):
    """Red on base: the target was copied first; a link to /dev/zero filled the disk."""
    (sec_box.outside / "private").write_text("x")
    (repo / "link").symlink_to(sec_box.outside / "private")
    rep = Report()
    rep.edit(repo / "link", "x", "y")
    where, applied, failures, _ = _run(rep, repo)
    assert applied == [] and "outside" in failures[0][1]
    assert not [p for p in where.rglob("*") if p.is_file()]


def test_a_folder_as_target_is_a_failure_not_a_crash(repo):
    """Red on base: the backup raised IsADirectoryError."""
    (repo / ".gitignore").mkdir()
    rep = Report()
    rep.edit(repo / ".gitignore", "", ".env\n")
    _, applied, failures, _ = _run(rep, repo)
    assert applied == [] and len(failures) == 1


def test_no_backup_means_no_write(repo, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError("unreadable")

    monkeypatch.setattr("prism_ai_lint.fix_applier.shutil.copy2", refuse)
    rep = Report()
    rep.edit(repo / "a.json", "{}\n", "[]\n")
    _, applied, failures, _ = _run(rep, repo)
    assert applied == [] and "no backup" in failures[0][1]
    assert (repo / "a.json").read_text() == "{}\n"
    with pytest.raises(PermissionError):
        FixApplier.backup([repo / "a.json"])
