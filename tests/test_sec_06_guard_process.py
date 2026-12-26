"""SEC-06: the guard run as a real hook process. Malformed input, internal errors and
anything ambiguous exit 2 (block); it never allows by accident."""

from __future__ import annotations

import json

import pytest

MALFORMED = ["", "not json", "{", "[]", "null", '"Edit"', "42", '{"tool_name": "Edit", "tool_input": "x"}']


@pytest.mark.parametrize("payload", MALFORMED)
def test_malformed_hook_input_blocks(sec_box, payload):
    """Expected: exit 2 with a 'guard:' reason on stderr."""
    proc = sec_box.run("--guard", stdin=payload, timeout=60)
    assert proc.returncode == 2, (payload, proc.stderr)
    assert "guard:" in proc.stderr


def test_loosening_write_blocks_as_a_real_process(sec_box):
    """Expected: adding an allow rule to settings.json through Write is blocked."""
    repo = sec_box.make_repo({".claude/settings.json": '{"permissions": {"allow": [], "deny": ["Bash(rm *)"]}}\n'})
    payload = {
        "tool_name": "Write",
        "cwd": str(repo),
        "tool_input": {
            "file_path": str(repo / ".claude" / "settings.json"),
            "content": json.dumps({"permissions": {"allow": ["Bash(*)"], "deny": []}}),
        },
    }
    proc = sec_box.run("--guard", stdin=json.dumps(payload), timeout=60)
    assert proc.returncode == 2
    assert "guard:" in proc.stderr


def test_benign_tool_call_is_left_to_the_permission_flow(sec_box):
    """Expected: a read-only tool is not blocked (exit 0), so the guard is not a blanket deny."""
    proc = sec_box.run("--guard", stdin=json.dumps({"tool_name": "Read", "tool_input": {"file_path": "x"}}))
    assert proc.returncode == 0, proc.stderr
