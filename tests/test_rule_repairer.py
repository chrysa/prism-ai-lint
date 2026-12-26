"""RuleRepairer: each repair, what it reports, and what it drops."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from prism_ai_lint.report import Report
from prism_ai_lint.rule_repairer import RuleRepairer

MAX_SECONDS = 5  # quadratic: minutes


def _repair(rule, key="deny", scope="project", style="keep"):
    rep = Report()
    out = RuleRepairer(key, scope, Path("settings.json"), rep, style).repair(rule)
    return out, [f.code for f in rep.findings]


@pytest.mark.parametrize(
    ("rule", "fixed", "code"),
    [
        ("Bash: git push *", "Bash(git push *)", "PERM_SYNTAX"),
        ("bash(ls", "Bash(ls)", "PERM_SYNTAX"),
        ("LS", "Read", "PERM_LEGACY_TOOL"),
        ("WebFetch(url:https://a.b/c)", "WebFetch(domain:a.b)", "PERM_PRIMARY_PARAM"),
        ("Bash(command:rm *)", "Bash(rm *)", "PERM_PRIMARY_PARAM"),
        ("WebFetch(https://a.b/c)", "WebFetch(domain:a.b)", "PERM_WEBFETCH"),
        ("Bash(git:* push)", "Bash(git * push)", "PERM_COLON_MID"),
        ("Read(/etc/passwd)", "Read(//etc/passwd)", "PERM_ABS_PATH"),
        ("Foo(x)", "Foo(x)", "PERM_UNKNOWN_TOOL"),
    ],
)
def test_repairs(rule, fixed, code):
    assert _repair(rule) == (fixed, [code])


@pytest.mark.parametrize("rule", [None, 3, " ", "(x)", "Bash("])
def test_unreadable_rules_are_dropped_and_reported(rule):
    assert _repair(rule) == (None, ["PERM_SYNTAX"])


def test_rules_claude_code_skips_are_dropped():
    assert _repair("mcp__gh__get(x)") == (None, ["PERM_MCP_PARENS"])
    assert _repair("mcp__*", key="allow") == (None, ["PERM_UNANCHORED_GLOB"])
    assert _repair("mcp__*", key="deny") == ("mcp__*", [])


def test_user_anchor_is_reported_in_user_scope_only():
    assert _repair("Read(/src/x)", scope="user") == ("Read(/src/x)", ["PERM_USER_ANCHOR"])
    assert _repair("Read(/src/x)") == ("Read(/src/x)", [])


def test_wildcard_style():
    assert _repair("Bash(git:*)", style="space") == ("Bash(git *)", ["PERM_STYLE"])
    assert _repair("Bash(git *)", style="colon") == ("Bash(git:*)", ["PERM_STYLE"])
    assert _repair("Bash(git *)", style="space") == ("Bash(git *)", [])


@pytest.mark.parametrize("rule", ["WebFetch(http://[bad)", "WebFetch(url:http://[bad)"])
def test_malformed_url_does_not_crash(rule):
    """Red on base: urlparse raised ValueError and the whole scan stopped."""
    out, _ = _repair(rule)
    assert out is not None and out.startswith("WebFetch(")


@pytest.mark.parametrize("rule", ["Edit(file_path:)", "Bash(command:)", "TodoWrite(x)"])
def test_an_allow_rule_never_loses_its_specifier(rule):
    """Red on base: the allow rule became the bare tool, i.e. every use of it."""
    out, codes = _repair(rule, key="allow")
    assert out == rule and len(codes) == 1
    assert _repair(rule, key="deny")[0] == rule.split("(")[0]


def test_long_blank_runs_stay_linear():
    start = time.monotonic()
    out, _ = _repair("Bash(a:*b" + " " * 200_000 + "x)")
    assert out is not None and out.startswith("Bash(a *b")
    assert time.monotonic() - start < MAX_SECONDS
