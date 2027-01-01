"""Applying an agent-contract conversion (#25): write the target only with
explicit human approval, back it up for undo, refuse a stale preview, a link or
an unreadable target, and converge (idempotent)."""

from __future__ import annotations

import io
import os
import subprocess
import sys

import pytest
from test_whole_file import OLD, TOO_LONG, full_disk

UNDO = ".cache/prism-ai-lint/trash/*/restore.sh"
APPLY = ("--convert-from", "claude", "--convert-to", "codex", "--apply-conversion", "--approve-conversion")


def _converter(linter_module):
    return linter_module.AgentConverter(redact=lambda s: s)


def test_apply_requires_approval(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule\n")
    conv = _converter(linter_module)
    out = conv.apply(tmp_path, "claude", "codex", approved=False, preview_existing=None)
    assert out["applied"] is False and "validation" in out["reason"].lower()
    assert not (tmp_path / "AGENTS.md").exists()


def test_apply_writes_with_approval_and_backs_up(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    conv = _converter(linter_module)
    backups: list[tuple[str, str]] = []
    out = conv.apply(
        tmp_path,
        "claude",
        "codex",
        approved=True,
        preview_existing=None,
        backup=lambda p, old: backups.append((p.name, old)),
    )
    assert out["applied"] is True
    assert (tmp_path / "AGENTS.md").read_text() == "# P\n\n- rule one\n"
    assert backups == [("AGENTS.md", None)]  # no previous content: the undo removes the new file


def test_apply_backs_up_existing_target(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    (tmp_path / "AGENTS.md").write_text("OLD\n")
    conv = _converter(linter_module)
    saved: list[tuple[str, str]] = []
    out = conv.apply(
        tmp_path,
        "claude",
        "codex",
        approved=True,
        preview_existing="OLD\n",
        backup=lambda p, old: saved.append((p.name, old)),
    )
    assert out["applied"] is True
    assert ("AGENTS.md", "OLD\n") in saved  # old content preserved for undo


def test_apply_refuses_stale_preview(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    (tmp_path / "AGENTS.md").write_text("CHANGED SINCE PREVIEW\n")
    conv = _converter(linter_module)
    # Reviewer saw an empty/older target; it changed on disk -> refuse.
    out = conv.apply(tmp_path, "claude", "codex", approved=True, preview_existing="OLD PREVIEW\n")
    assert out["applied"] is False and "stale" in out["reason"].lower()
    assert (tmp_path / "AGENTS.md").read_text() == "CHANGED SINCE PREVIEW\n"  # untouched


def test_apply_is_idempotent(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    conv = _converter(linter_module)
    conv.apply(tmp_path, "claude", "codex", approved=True, preview_existing=None)
    again = conv.apply(
        tmp_path, "claude", "codex", approved=True, preview_existing=(tmp_path / "AGENTS.md").read_text()
    )
    assert again["applied"] is False and "matches" in again["reason"].lower()


@pytest.mark.parametrize("exists", [True, False], ids=["linked file", "dangling link"])
def test_apply_never_follows_a_linked_target(linter_module, tmp_path, exists):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    outside = tmp_path / "outside.md"
    if exists:
        outside.write_text("PRECIOUS\n")
    (repo / "AGENTS.md").symlink_to(outside)
    out = _converter(linter_module).apply(repo, "claude", "codex", approved=True, preview_existing=None)
    assert out["applied"] is False and "refused" in out["reason"]
    assert (outside.read_text() if outside.exists() else None) == ("PRECIOUS\n" if exists else None)
    assert (repo / "AGENTS.md").is_symlink()


def test_apply_keeps_a_target_it_cannot_read(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    (tmp_path / "AGENTS.md").write_bytes(b"caf\xe9\n")  # not UTF-8: no preview and no backup could show it
    out = _converter(linter_module).apply(tmp_path, "claude", "codex", approved=True, preview_existing=None)
    assert out["applied"] is False and "refused" in out["reason"]
    assert (tmp_path / "AGENTS.md").read_bytes() == b"caf\xe9\n"


def test_a_refused_target_is_a_failed_run_without_an_undo_message(sec_box):
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    (repo / "AGENTS.md").symlink_to(sec_box.outside / "AGENTS.md")
    proc = sec_box.run(str(repo), *APPLY)
    assert proc.returncode == 1
    assert "refused" in proc.stdout and "undo" not in proc.stdout
    assert list(sec_box.outside.iterdir()) == []


def test_the_undo_script_removes_a_target_the_conversion_created(sec_box):
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    before = sec_box.snapshot(repo)
    assert sec_box.run(str(repo), *APPLY).returncode == 0
    assert (repo / "AGENTS.md").is_file()
    (script,) = sec_box.home.glob(UNDO)
    subprocess.run(["sh", str(script)], check=True)
    assert sec_box.snapshot(repo) == before


def test_the_undo_gives_back_the_bytes_of_the_target(sec_box):
    """Windows line ends included."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    target = repo / "AGENTS.md"
    target.write_bytes(b"# Old\r\n\r\n- rule\r\n")
    assert sec_box.run(str(repo), *APPLY).returncode == 0
    assert target.read_text() == "# P\n\n- rule one\n"
    (script,) = sec_box.home.glob(UNDO)
    subprocess.run(["sh", str(script)], check=True)
    assert target.read_bytes() == b"# Old\r\n\r\n- rule\r\n"


@pytest.mark.parametrize("old", [None, "# Old\n"], ids=["new target", "changed target"])
def test_the_undo_respects_what_came_after_the_conversion(sec_box, old):
    """The rules of every restore.sh (D-058): a link is left alone, and an edited text is kept."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"} | ({"AGENTS.md": old} if old else {}))
    target = repo / "AGENTS.md"
    assert sec_box.run(str(repo), *APPLY).returncode == 0
    (script,) = sec_box.home.glob(UNDO)
    target.rename(sec_box.outside / "AGENTS.md")
    target.symlink_to(sec_box.outside / "AGENTS.md")
    assert subprocess.run(["sh", str(script)], check=False).returncode == 1
    assert (sec_box.outside / "AGENTS.md").read_text() == "# P\n\n- rule one\n"
    assert target.is_symlink()

    target.unlink()
    target.write_text("Edited since\n")
    assert subprocess.run(["sh", str(script)], check=False).returncode == 0
    assert (target.read_text() if target.exists() else None) == old
    assert [path.read_text() for path in script.parent.glob("undone-*")] == ["Edited since\n"]


def test_a_new_target_has_its_undo_even_when_the_result_cannot_be_printed(linter_module, sec_box, monkeypatch):
    """Red on base: the reader of the output had closed the pipe, and the new file stayed without an undo."""

    class ClosedPipe(io.StringIO):
        def write(self, text):
            raise BrokenPipeError

    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    before = sec_box.snapshot(repo)
    monkeypatch.setattr(sys, "stdout", ClosedPipe())
    with pytest.raises(BrokenPipeError):
        linter_module.main([str(repo), *APPLY])
    assert (repo / "AGENTS.md").is_file()
    (script,) = sec_box.home.glob(UNDO)
    subprocess.run(["sh", str(script)], check=True)
    assert sec_box.snapshot(repo) == before


def test_no_undo_no_new_target(sec_box):
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    trash = sec_box.home / ".cache" / "prism-ai-lint" / "trash"
    trash.parent.mkdir(parents=True)
    trash.write_text("a file is in the way of the undo script\n")
    proc = sec_box.run(str(repo), *APPLY)
    assert proc.returncode == 1 and "write failed" in proc.stdout
    assert not (repo / "AGENTS.md").exists()


@pytest.mark.parametrize("old", [None, OLD], ids=["new target", "changed target"])
def test_a_target_that_can_not_be_written_whole_stays_as_it_was(linter_module, sec_box, capsys, old):
    """Red on 2219343: AGENTS.md was cut at the limit, and nothing said where its old text was."""
    repo = sec_box.make_repo({"CLAUDE.md": TOO_LONG} | ({"AGENTS.md": old} if old else {}))
    with full_disk():
        assert linter_module.main([str(repo), *APPLY]) == 1
    target = repo / "AGENTS.md"
    assert (target.read_text() if target.exists() else None) == old
    said = capsys.readouterr().out
    assert "write failed" in said
    (script,) = sec_box.home.glob(UNDO)
    assert "restore.sh" in said
    assert subprocess.run(["sh", str(script)], check=False).returncode == 0
    assert (target.read_text() if target.exists() else None) == old


def test_a_new_target_never_lands_on_what_came_in_between(linter_module, sec_box):
    """Red on 2219343: the write followed a link that was made after the check."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n"})
    place = sec_box.outside / "AGENTS.md"

    def link_it(path, _old):
        path.symlink_to(place)

    options = {"approved": True, "preview_existing": None, "backup": link_it}
    out = _converter(linter_module).apply(repo, "claude", "codex", **options)
    assert out["applied"] is False
    assert not place.exists()


def test_a_source_name_that_is_not_utf8_empties_no_target(linter_module, tmp_path):
    """The source names are part of the output; the target was opened, thus emptied, before they were encoded."""
    rules = tmp_path / ".claude" / "rules"
    rules.mkdir(parents=True)
    (tmp_path / "CLAUDE.md").write_text("# P\n\n- rule one\n")
    (rules / os.fsdecode(b"caf\xe9.md")).write_text("- rule two\n")
    (tmp_path / "AGENTS.md").write_text("OLD\n")
    out = _converter(linter_module).apply(tmp_path, "claude", "codex", approved=True, preview_existing="OLD\n")
    assert out["applied"] is False and "write failed" in out["reason"]
    assert (tmp_path / "AGENTS.md").read_text() == "OLD\n"


@pytest.mark.parametrize(
    ("source", "cause"),
    [
        ("link", "UNSAFE_SOURCE [CLAUDE.md]: Symlinked paths are not read. (+1 more)"),
        (b"caf\xe9\n", "UNREADABLE_SOURCE [CLAUDE.md]: Cannot read UTF-8 instruction content. (+1 more)"),
        (None, "NO_SOURCE [.]: No readable source instruction documents found."),
    ],
    ids=["linked", "unreadable", "absent"],
)
def test_a_refused_source_is_a_failed_run_that_names_the_cause(sec_box, source, cause):
    """Red on base: exit code 0, and a message that named no diagnostic."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    if source == "link":
        (sec_box.outside / "CLAUDE.md").write_text("PRIVATE\n")
        (repo / "CLAUDE.md").symlink_to(sec_box.outside / "CLAUDE.md")
    elif source:
        (repo / "CLAUDE.md").write_bytes(source)
    proc = sec_box.run(str(repo), *APPLY)
    assert proc.returncode == 1
    assert proc.stdout.strip().endswith(cause)
    assert not (repo / "AGENTS.md").exists()


def test_a_repository_given_through_a_link_is_converted_once(sec_box):
    """Red on base: nothing written, exit code 0. The path comes from the user; the scan resolves it too."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule one\n"})
    (sec_box.root / "alias").symlink_to(repo, target_is_directory=True)
    assert sec_box.run(str(sec_box.root / "alias"), *APPLY).returncode == 0
    assert (repo / "AGENTS.md").read_text() == "# P\n\n- rule one\n"
    again = sec_box.run(str(repo), *APPLY)
    assert again.returncode == 0 and "nothing to write" in again.stdout


def test_a_target_with_a_second_name_outside_is_refused(sec_box):
    """Red on 1e573e6: the file of the user changed under its other name."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n\n- rule\n"})
    outside = sec_box.outside / "mine.md"
    outside.write_text("MINE\n")
    os.link(outside, repo / "AGENTS.md")
    proc = sec_box.run(str(repo), *APPLY)
    assert proc.returncode == 1
    assert "several hard links" in proc.stdout
    assert outside.read_text() == "MINE\n"
