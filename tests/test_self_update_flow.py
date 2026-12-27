"""The update check against a real local remote: it offers a fast-forward only, and pulls only after a yes."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from prism_ai_lint.self_update import SelfUpdater
from prism_ai_lint.self_update_config import SelfUpdateConfig

ARGS = SimpleNamespace(no_update_check=False, format="text", quiet=False)


def _git(path, *args):
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "commit.gpgsign=false")
    cmd = ["git", "-C", str(path), *identity, *args]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def clone(tmp_path, monkeypatch):
    """A clone one commit behind its remote."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-config"))
    remote, local = tmp_path / "remote", tmp_path / "local"
    subprocess.run(["git", "init", "-q", "-b", "main", str(remote)], check=True)
    (remote / "a.txt").write_text("1\n", encoding="utf-8")
    _git(remote, "add", ".")
    _git(remote, "commit", "-qm", "one")
    subprocess.run(["git", "clone", "-q", str(remote), str(local)], check=True, capture_output=True)
    (remote / "a.txt").write_text("2\n", encoding="utf-8")
    _git(remote, "commit", "-qam", "two")
    return local


def _updater(clone, tmp_path):
    config = SelfUpdateConfig(source_root=clone, cache_path=tmp_path / "cache" / "update.json")
    return SelfUpdater(config)


def _terminal(monkeypatch, answer):
    monkeypatch.setattr("sys.stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("sys.stderr.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda: answer)
    monkeypatch.setattr("prism_ai_lint.self_update.UpdateFollowUp", lambda _git: SimpleNamespace(offer=lambda *_: None))


def test_without_a_terminal_the_command_is_printed(clone, tmp_path, capsys):
    updater = _updater(clone, tmp_path)
    updater.check(ARGS, force=True)
    assert "pull --ff-only origin main" in capsys.readouterr().err
    assert updater.updated is False
    assert updater._due() is False  # checked just now
    assert (clone / "a.txt").read_text(encoding="utf-8") == "1\n"


@pytest.mark.parametrize(("answer", "content"), [("y", "2\n"), ("n", "1\n")])
def test_pull_needs_a_yes(clone, tmp_path, monkeypatch, answer, content):
    _terminal(monkeypatch, answer)
    updater = _updater(clone, tmp_path)
    updater.check(ARGS, force=True)
    assert updater.updated is (answer == "y")
    assert (clone / "a.txt").read_text(encoding="utf-8") == content


def test_dirty_tree_is_never_pulled(clone, tmp_path, monkeypatch, capsys):
    _terminal(monkeypatch, "y")
    (clone / "b.txt").write_text("x\n", encoding="utf-8")
    _updater(clone, tmp_path).check(ARGS, force=True)
    assert "not clean" in capsys.readouterr().err
    assert (clone / "a.txt").read_text(encoding="utf-8") == "1\n"


def test_up_to_date_diverged_other_branch_and_missing_remote(clone, tmp_path, capsys):
    updater = _updater(clone, tmp_path)
    (clone / "a.txt").write_text("3\n", encoding="utf-8")
    _git(clone, "commit", "-qam", "local")
    updater.check(ARGS, force=True)
    assert "non-fast-forward" in capsys.readouterr().err
    _git(clone, "reset", "-q", "--hard", "origin/main")
    _git(clone, "pull", "-q", "--ff-only")
    updater.check(ARGS, force=True)
    assert "up to date" in capsys.readouterr().out
    _git(clone, "remote", "set-url", "origin", str(tmp_path / "absent"))
    updater.check(ARGS, force=True)
    assert "update check failed" in capsys.readouterr().err
    _git(clone, "switch", "-qc", "feature")
    updater.check(ARGS, force=True)
    assert "current branch is 'feature'" in capsys.readouterr().out
