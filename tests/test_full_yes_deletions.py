"""An unattended --full-yes (no terminal) keeps duplicate files unless --allow-deletions is given."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _app(m, monkeypatch, tty, allow):
    monkeypatch.setattr(m.sys.stdin, "isatty", lambda: tty)
    app = m._tui_app()
    app.full_yes = True
    app.allow_deletions = allow
    app.repos = []
    app._start_session(user_scope=False)
    return app


@pytest.mark.parametrize(("tty", "allow", "expected"), [(False, False, "g"), (False, True, ""), (True, False, "")])
def test_duplicate_removal_needs_a_terminal_or_the_flag(linter_module, monkeypatch, tty, allow, expected):
    app = _app(linter_module, monkeypatch, tty, allow)
    assert app._duplicate_answer([{}, {}], [1]) == expected
    assert app.done.get("skipped actions", 0) == (expected == "g")


def test_group_without_recommendation_is_kept(linter_module, monkeypatch):
    assert _app(linter_module, monkeypatch, False, True)._duplicate_answer([{}, {}], []) == "g"


def test_allow_deletions_alone_is_refused():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "prism-ai-lint.py"), ".", "--allow-deletions", "--no-update-check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "--allow-deletions" in proc.stderr
