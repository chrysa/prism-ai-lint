"""SEC-04: --fix (and --fix --generate) run twice: the second run changes nothing."""

from __future__ import annotations

import json

import pytest

FILES = {
    ".claude/settings.json": '{\n  "permissions": {"allow": ["Task(*)"], "deny": [],},\n}\n',
    ".mcp.json": '{"mcpServers": {},}\n',
    "CLAUDE.md": "# svc\n\nRun the tests.\n",
    "pyproject.toml": "[project]\nname = 'svc'\n",
}


@pytest.mark.parametrize("extra", [(), ("--generate",)])
def test_second_fix_run_applies_nothing(sec_box, extra):
    """Expected: run 1 applies repairs; run 2 applies none and the tree is byte-identical."""
    repo = sec_box.make_repo(FILES)
    args = (str(repo), "--fix", *extra, "--no-cli", "--no-history", "--format", "json")

    first = json.loads(sec_box.run(*args).stdout)
    after_first = sec_box.snapshot(repo)
    second = json.loads(sec_box.run(*args).stdout)

    assert first["applied"], "the fixture must contain something to repair"
    assert second["applied"] == []
    assert second["pending_changes"] == []
    assert sec_box.snapshot(repo) == after_first
