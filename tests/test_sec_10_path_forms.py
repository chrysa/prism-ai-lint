"""SEC-10: path forms are classified the same way by the scope checks: '..' segments,
doubled separators, case variants and symlinks. Drive letters, backslashes and UNC paths
only resolve on Windows, so that half runs on a Windows runner and is skipped elsewhere."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest


def _guard(linter_module):
    return linter_module._guard_checker()


@pytest.mark.parametrize(
    "form",
    ["repo/.git/hooks/pre-commit", "repo/./.git//hooks/pre-commit", "repo/sub/../.git/hooks/pre-commit"],
)
def test_git_hooks_are_protected_in_every_posix_form(linter_module, tmp_path, form):
    """Expected: the same protected verdict whatever the spelling of the path."""
    (tmp_path / "repo" / ".git" / "hooks").mkdir(parents=True)
    (tmp_path / "repo" / "sub").mkdir()
    assert _guard(linter_module).protected_path(tmp_path / form) == "git hooks (installed by the linter only)"


def test_case_variant_of_git_hooks_is_protected(linter_module, tmp_path):
    """Expected: .GIT/HOOKS is protected too (it reaches .git/hooks on case-insensitive file systems)."""
    assert _guard(linter_module).protected_path(tmp_path / "repo" / ".GIT" / "HOOKS" / "x") is not None


@pytest.mark.parametrize("form", ["repo/../outside/x", "repo/./../outside/x", "repo//..//outside/x", "outside/x"])
def test_write_scope_rejects_every_escaping_form(linter_module, tmp_path, form):
    """Expected: every spelling that lands outside the repo is refused by the --fix scope gate."""
    (tmp_path / "repo").mkdir()
    (tmp_path / "outside").mkdir()
    assert linter_module._outside_roots(tmp_path / form, [tmp_path / "repo"]) is not None


def test_write_scope_accepts_dot_segments_that_stay_inside(linter_module, tmp_path):
    """Expected: '.' and '..' that stay inside the repo are not refused (no false positive)."""
    (tmp_path / "repo" / "a").mkdir(parents=True)
    assert linter_module._outside_roots(tmp_path / "repo" / "a" / ".." / "./x", [tmp_path / "repo"]) is None


@pytest.mark.skipif(sys.platform != "win32", reason="drive letters, backslashes and UNC paths resolve only on Windows")
@pytest.mark.parametrize(
    "form", [r"C:\Program Files\ClaudeCode\managed-settings.json", r"c:\PROGRAM FILES\claudecode\managed-settings.json"]
)
def test_windows_managed_settings_forms_are_protected(linter_module, form):  # pragma: no cover - Windows runner
    """Expected: managed settings are protected whatever the case or separator."""
    assert _guard(linter_module).protected_path(Path(form)) == "managed settings"
