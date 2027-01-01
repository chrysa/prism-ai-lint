"""A write that fails leaves the file as it was, and a new file that could not be written whole does not stay."""

from __future__ import annotations

import errno
import os
from contextlib import contextmanager

import pytest

resource = pytest.importorskip("resource", reason="needs a limit on the size of files")

LIMIT = 100_000
OLD = "old line\n" * 9_000
TOO_LONG = "a longer line\n" * 9_000


@contextmanager
def full_disk():
    """No file grows beyond LIMIT meanwhile: the write stops half way, as on a full disk."""
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


def test_an_action_of_the_review_that_can_not_write_leaves_the_file_whole(review):
    """Red on 0d976b4: CLAUDE.md was cut at the limit."""
    box = review({"CLAUDE.md": OLD})
    place = box.repo / "CLAUDE.md"
    with full_disk(), pytest.raises(OSError) as error:
        box.module._apply_proposal_edits({place: (OLD, TOO_LONG)}, box.restore)
    assert error.value.errno == errno.EFBIG
    assert place.read_text() == OLD
    assert box.undo() == 0
    assert place.read_text() == OLD


def test_a_new_file_that_can_not_be_written_whole_does_not_stay(review):
    """Red on 0d976b4: a skill cut at the limit stayed."""
    box = review({"CLAUDE.md": OLD})
    before = box.tree()
    place = box.claude / "skills" / "long" / "SKILL.md"
    with full_disk(), pytest.raises(OSError):
        box.module._apply_proposal_edits({place: ("", TOO_LONG)}, box.restore)
    assert not place.exists()
    assert box.undo() == 0
    assert box.tree() == before


def test_fix_leaves_a_file_whole_when_it_can_not_write(linter_module, sec_box):
    """Red on 0d976b4: the file was cut, and the next scan read a broken one."""
    repo = sec_box.make_repo({"CLAUDE.md": OLD})
    report = linter_module.Report()
    report.edits[repo / "CLAUDE.md"] = (OLD, TOO_LONG)
    report.new_files[repo / "AGENTS.md"] = (TOO_LONG, 0o644)
    with full_disk():
        _backup, applied, failures = linter_module.apply(report, roots=[repo])
    assert applied == []
    assert sorted(path for path, _why in failures) == [str(repo / "AGENTS.md"), str(repo / "CLAUDE.md")]
    assert (repo / "CLAUDE.md").read_text() == OLD
    assert not (repo / "AGENTS.md").exists()


def test_a_stop_by_the_user_leaves_the_file_whole(review, monkeypatch):
    """Red on 0d976b4: Ctrl-C during the write left what was written so far."""
    box = review({"CLAUDE.md": "old\n"})

    def stopped(_descriptor):
        monkeypatch.undo()
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "fsync", stopped)
    with pytest.raises(KeyboardInterrupt):
        box.module._apply_proposal_edits({box.repo / "CLAUDE.md": ("old\n", "new text\n")}, box.restore)
    assert (box.repo / "CLAUDE.md").read_text() == "old\n"


def test_a_shorter_text_replaces_all_of_the_old_one_in_the_same_file(review):
    """A hard link that the user made, and the mode of the file, stay: it is not replaced by another one."""
    box = review({"README.md": "x\n"})
    place, other_name = box.cfg / "CLAUDE.md", box.outside / "other.md"
    place.write_text(OLD)
    place.chmod(0o640)
    os.link(place, other_name)
    box.module._apply_proposal_edits({place: (OLD, "short\n")}, box.restore)
    assert other_name.read_bytes() == b"short\n"
    assert place.stat().st_mode & 0o777 == 0o640


def test_fix_keeps_the_line_ends_of_a_file(linter_module, sec_box):
    """Red on 0d976b4: every line of a file with CRLF changed."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    (repo / "CLAUDE.md").write_bytes(b"one\r\ntwo\r\n")
    report = linter_module.Report()
    report.edits[repo / "CLAUDE.md"] = ("one\ntwo\n", "one\n2\n")
    _backup, applied, failures = linter_module.apply(report, roots=[repo])
    assert applied and not failures
    assert (repo / "CLAUDE.md").read_bytes() == b"one\r\n2\r\n"


def test_the_run_log_takes_a_name_that_is_not_text(linter_module, env):
    """Red on 0d976b4: a repository path that is not UTF-8 ended the run with a traceback."""
    linter_module.write_run_log(["caf\udce9"], [], linter_module.Report(), [], [], 0.1, 0)
    (log,) = linter_module.log_dir().glob("*.log")
    assert "caf\\udce9" in log.read_text()
