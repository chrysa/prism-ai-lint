"""Restore scripts are shell: a file name from a scanned project must never become a command."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from prism_ai_lint.local_marketplace import LocalMarketplace
from prism_ai_lint.restore_log import RestoreLog

HOSTILE = [
    "a'b.md",
    "a'; touch PWNED; '.md",
    "x$(touch PWNED).md",
    "y`touch PWNED`.md",
    "z;touch PWNED;.md",
    "line\ntouch PWNED\n.md",
]


def _run_restore(restore, cwd):
    subprocess.run(["sh", str(restore.script)], cwd=cwd, check=True)


@pytest.mark.parametrize("name", HOSTILE)
def test_family_to_plugin_restore_line_is_inert_and_works(linter_module, tmp_path, monkeypatch, name):
    m = linter_module
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    (tmp_path / "cfg").mkdir()
    src = tmp_path / "proj" / "agents"
    src.mkdir(parents=True)
    f = src / name
    f.write_text("---\nname: demo\n---\nbody\n")
    members = [{"kind": "agent", "path": f, "name": "demo", "desc": ""}]
    restore = RestoreLog(tmp_path / "trash" / "restore.sh")
    pol = m.load_policy(None, [tmp_path])
    m._family_to_plugin(members, "demo", pol, restore)
    assert not f.exists()
    work = tmp_path / "work"
    work.mkdir()
    _run_restore(restore, work)
    assert f.read_text().startswith("---")
    assert not (work / "PWNED").exists()
    assert not (tmp_path / "PWNED").exists()


@pytest.mark.parametrize("name", HOSTILE)
def test_trash_restore_line_is_inert_and_works(linter_module, tmp_path, name):
    copy = tmp_path / "proj" / name
    copy.parent.mkdir()
    copy.write_text("body\n")
    restore = RestoreLog(tmp_path / "trash" / "restore.sh")
    linter_module._trash(copy, tmp_path / "trash", restore)
    assert not copy.exists()
    work = tmp_path / "work"
    work.mkdir()
    _run_restore(restore, work)
    assert copy.read_text() == "body\n"
    assert not list(tmp_path.rglob("PWNED"))


@pytest.mark.skipif(sys.platform != "linux", reason="other systems refuse file names that are not UTF-8")
def test_undo_script_keeps_the_bytes_of_a_file_name(linter_module, tmp_path):
    copies = [tmp_path / "proj" / os.fsdecode(name) for name in (b"caf\xe9.md", b"a\rb.md", "été.md".encode())]
    copies[0].parent.mkdir()
    log = RestoreLog(tmp_path / "trash" / "restore.sh")
    for copy in copies:
        copy.write_text("body\n")
        linter_module._trash(copy, tmp_path / "trash", log)
    subprocess.run(["sh", str(log.script)], check=True)
    assert [copy.read_text() for copy in copies] == ["body\n"] * 3


@pytest.mark.parametrize("bad", ["../../evil", "Has Space", "UPPER", "", "x" * 80, "a/b"])
def test_marketplace_name_from_policy_is_validated(linter_module, tmp_path, monkeypatch, bad):
    m = linter_module
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    pol = m.load_policy(None, [tmp_path])
    pol["restructure"]["marketplace_name"] = bad
    assert LocalMarketplace(pol).name == "personal"


def test_valid_marketplace_name_is_kept(linter_module, tmp_path, monkeypatch):
    m = linter_module
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    pol = m.load_policy(None, [tmp_path])
    pol["restructure"]["marketplace_name"] = "team-tools"
    assert LocalMarketplace(pol).name == "team-tools"
