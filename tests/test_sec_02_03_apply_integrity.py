"""SEC-02 (a file changed between scan and apply) and SEC-03 (a write fails mid-apply)."""

from __future__ import annotations

import errno
from pathlib import Path
from types import SimpleNamespace

import pytest

from prism_ai_lint import _runtime
from prism_ai_lint.restore_log import RestoreLog
from prism_ai_lint.tui_app import TuiApp


def test_sec02_file_changed_since_the_scan_is_not_overwritten(linter_module, sec_box):
    """Expected: the concurrent edit survives; the repair is reported as refused."""
    m = linter_module
    repo = sec_box.make_repo({"settings.json": "{}\n"})
    path = repo / "settings.json"
    rep = m.Report()
    rep.edit(path, "{}\n", '{"a": 1}\n')
    path.write_text('{"user": "edit"}\n', encoding="utf-8")  # changed after the scan

    _, applied, failures = m.apply(rep, roots=[repo])

    assert applied == []
    assert path.read_text(encoding="utf-8") == '{"user": "edit"}\n'
    assert failures and "changed since the scan" in failures[0][1]


def test_sec02_unchanged_file_is_still_repaired(linter_module, sec_box):
    """Expected: the staleness check does not block the normal path."""
    m = linter_module
    repo = sec_box.make_repo({"settings.json": "{}\n"})
    rep = m.Report()
    rep.edit(repo / "settings.json", "{}\n", '{"a": 1}\n')

    _, applied, failures = m.apply(rep, roots=[repo])

    assert failures == []
    assert applied and (repo / "settings.json").read_text(encoding="utf-8") == '{"a": 1}\n'


def test_sec03_write_error_mid_apply_keeps_a_backup_of_every_target(linter_module, sec_box, monkeypatch):
    """Expected: the first file is written, the second fails (ENOSPC) and is reported; the
    backup taken before any write holds both originals, so the restore path is complete."""
    m = linter_module
    repo = sec_box.make_repo({"a.json": "{}\n", "b.json": "[]\n"})
    rep = m.Report()
    rep.edit(repo / "a.json", "{}\n", '{"a": 1}\n')
    rep.edit(repo / "b.json", "[]\n", "[1]\n")
    real_open = Path.open

    def failing_open(self, mode="r", *args, **kwargs):
        if self.name == "b.json" and "+" in mode:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", failing_open)
    where, applied, failures = m.apply(rep, roots=[repo])

    assert applied == [f"updated {repo / 'a.json'}"]
    assert [p for p, _ in failures] == [str(repo / "b.json")]
    assert "No space left" in failures[0][1]
    assert (repo / "b.json").read_text(encoding="utf-8") == "[]\n"
    saved = {p.name: p.read_text(encoding="utf-8") for p in Path(where).rglob("*.json")}
    assert saved == {"a.json": "{}\n", "b.json": "[]\n"}


def test_sec02_existing_file_that_can_not_be_read_is_not_overwritten(linter_module, sec_box, monkeypatch):
    """Expected: a file too large to read back is not treated as empty and replaced."""
    m = linter_module
    repo = sec_box.make_repo({".gitignore": "x" * 64 + "\n"})
    path = repo / ".gitignore"
    rep = m.Report()
    rep.edit(path, "", ".env\n")
    monkeypatch.setattr(_runtime, "MAX_READ_BYTES", 10)

    _, applied, failures = m.apply(rep, roots=[repo])

    assert applied == []
    assert path.read_text(encoding="utf-8") == "x" * 64 + "\n"
    assert failures and "can not be read back" in failures[0][1]


def test_new_file_is_not_created_through_a_symlink_planted_after_the_check(linter_module, sec_box):
    """Expected: a symlink appearing at a new-file path after the scope check is not followed (F-018)."""
    m = linter_module
    repo = sec_box.make_repo({"a.txt": "a\n"})
    victim = sec_box.outside / "victim.txt"
    planted = repo / "new.txt"
    planted.symlink_to(victim)  # dangling: p.exists() is False, as if planted just after the check

    with pytest.raises(FileExistsError):
        m._create_exclusive(planted, "payload\n")

    assert not victim.exists()


def test_a_file_with_two_names_is_repaired_once(linter_module, sec_box):
    """Red on base: the second name was reported as changed since the scan, by the repair of the first one."""
    m = linter_module
    repo = sec_box.make_repo({"shared/settings.json": "{}\n"})
    (repo / ".claude").symlink_to("shared")
    rep = m.Report()
    names = [repo / "shared" / "settings.json", repo / ".claude" / "settings.json"]
    for path in names:
        rep.edits[path] = ("{}\n", '{"a": 1}\n')

    _, applied, failures = m.apply(rep, roots=[repo])

    assert applied == [f"updated {names[0]}"]
    assert failures == []


def test_tui_write_refuses_a_file_changed_since_it_was_read(linter_module, sec_box):
    """Expected: the TUI writer leaves a concurrently edited file alone (F-017)."""
    m = linter_module
    repo = sec_box.make_repo({"agent.md": "edited elsewhere\n"})
    restore = RestoreLog(sec_box.home / "restore.sh")
    app = SimpleNamespace(services=SimpleNamespace(ensure_in_scope=m.ensure_in_scope), restore=restore)

    with pytest.raises(OSError, match="changed since the scan"):
        TuiApp._write_text(app, repo / "agent.md", "new\n", old="original\n")

    assert (repo / "agent.md").read_text(encoding="utf-8") == "edited elsewhere\n"
