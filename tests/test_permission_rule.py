"""PermissionRule: what a rule covers and its rtk forms."""

from __future__ import annotations

import pytest

from prism_ai_lint.permission_rule import PermissionRule


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("Bash(git *)", "Bash(git push *)", True),
        ("Bash(git:*)", "Bash(git push)", True),
        ("Bash(git*)", "Bash(gitk)", True),
        ("Bash(git *)", "Bash(gitk)", False),
        ("Bash(rm *)", "Bash(rm*)", False),
        ("Bash(rm:*)", "Bash(rm *)", True),
        ("Bash", "Bash(ls)", True),
        ("Bash(*)", "Bash", True),
        ("Bash(git *)", "Bash", False),
        ("Bash(git push)", "Bash(git push origin)", False),
        ("Bash(* push *)", "Bash(git push x)", False),
        ("Bash(git *)", "Bash(git *)", False),
        ("Bash(git *)", "PowerShell(git push)", False),
        ("Read(src/*)", "Read(src/a)", False),
        ("mcp__gh", "mcp__gh__get", True),
        ("mcp__gh__*", "mcp__gh__get", True),
        ("mcp__gh__get", "mcp__gh__get__x", True),
        ("mcp__gh", "mcp__other__get", False),
        ("(broken", "Bash(ls)", False),
    ],
)
def test_covers(a, b, expected):
    assert PermissionRule.covers(a, b) is expected


@pytest.mark.parametrize(
    ("rule", "command"),
    [("Bash(rtk git push *)", "git push"), ("Bash(ls:*)", "ls"), ("Read(x)", None), ("Bash", None), ("", None)],
)
def test_command_of(rule, command):
    assert PermissionRule.command_of(rule) == command


def test_matches_prefix_stops_at_a_word():
    assert PermissionRule.matches_prefix("Bash(git push origin)", ["git push"]) == "git push"
    assert PermissionRule.matches_prefix("Bash(git pushx)", ["git push"]) is None
    assert PermissionRule.matches_prefix("Read(git push)", ["git push"]) is None


def test_rtk_forms():
    assert PermissionRule.rtk_wrap("Bash(git status)", []) == "Bash(rtk git status)"
    for unchanged in ("Bash(rtk git status)", "Bash(cd x)", "Bash(* x)", "Read(x)"):
        assert PermissionRule.rtk_wrap(unchanged, ["cd"]) == unchanged
    assert PermissionRule.rtk_twin("Bash(rtk git push *)", []) == "Bash(git push *)"
    assert PermissionRule.rtk_twin("Bash(git push *)", []) == "Bash(rtk git push *)"
    for no_twin in ("Bash(cd x)", "Bash(~/.ssh/**)", "Bash(bin/x)", "Read(x)"):
        assert PermissionRule.rtk_twin(no_twin, ["cd"]) is None
