"""Applying an agent-contract conversion (#25): write the target only with
explicit human approval, back it up for undo, refuse a stale preview, a link or
an unreadable target, and converge (idempotent)."""

from __future__ import annotations

import subprocess

import pytest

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
    assert out["applied"] is True and out["created"] is True
    assert (tmp_path / "AGENTS.md").read_text() == "# P\n\n- rule one\n"
    assert backups == []  # nothing to back up when the target did not exist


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
    assert out["applied"] is True and out["created"] is False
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
    (script,) = sec_box.home.glob(".cache/prism-ai-lint/trash/*/restore.sh")
    subprocess.run(["sh", str(script)], check=True)
    assert sec_box.snapshot(repo) == before
