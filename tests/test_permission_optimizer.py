"""PermissionOptimizer: the permissions block only gets tighter."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from prism_ai_lint.permission_optimizer import PermissionOptimizer
from prism_ai_lint.report import Report


def _optimize(linter_module, perms, *, scope="user", rtk=False, rewrites=(), dead=(), **pol):
    policy = copy.deepcopy(linter_module.DEFAULT_POLICY)
    policy["permissions"].update({"require_rtk": rtk, **pol})
    rep = Report()
    optimizer = PermissionOptimizer(
        policy, Path("settings.json"), rep, scope, lambda c: c.split()[0] in rewrites, lambda c: c.split()[0] in dead
    )
    return optimizer.optimize(perms, sandbox_on=False), {f.code for f in rep.findings}


def test_allow_is_narrowed(linter_module):
    out, codes = _optimize(
        linter_module,
        {
            "allow": ["Bash(*)", "Bash(git push *)", "Bash(rm x)", "Bash(make *)", "Bash(make all)"],
            "deny": ["Bash(rm *)"],
        },
        forbidden_allow=["Bash(*)"],
        external_action_prefixes=["git push"],
    )
    assert out == {"allow": ["Bash(make *)"], "ask": ["Bash(git push *)"], "deny": ["Bash(rm *)"]}
    assert codes == {"PERM_TOO_BROAD", "PERM_EXTERNAL_ACTION", "PERM_DEAD_ALLOW", "PERM_SHADOWED"}


def test_broad_commands_are_reported_not_changed(linter_module):
    allow = ["Bash(npx *)", "Bash(rtk proxy *)", "Bash(git * main)"]
    out, codes = _optimize(linter_module, {"allow": allow}, exec_runners=["npx"])
    assert out["allow"] == allow
    assert {"PERM_EXEC_RUNNER", "PERM_WILDCARD_EARLY"} <= codes


def test_ask_shadow_and_readonly(linter_module):
    out, codes = _optimize(linter_module, {"allow": ["Bash(make all)", "Bash(ls *)"], "ask": ["Bash(make *)"]})
    assert out["allow"] == ["Bash(make all)"]
    assert {"PERM_ASK_SHADOW", "PERM_READONLY"} <= codes


@pytest.mark.parametrize(
    ("mode", "scope", "kept", "code"),
    [
        ("bypassPermissions", "project", False, "PERM_MODE_DEAD"),
        ("bypassPermissions", "user", True, "PERM_BYPASS"),
        ("nope", "user", True, "PERM_MODE_UNKNOWN"),
        (["x"], "user", True, "PERM_MODE_UNKNOWN"),
    ],
)
def test_default_mode(linter_module, mode, scope, kept, code):
    out, codes = _optimize(linter_module, {"defaultMode": mode}, scope=scope, required_deny=[])
    assert ("defaultMode" in out) is kept
    assert codes == {code}


def test_rtk_routing_and_twins(linter_module):
    out, codes = _optimize(
        linter_module,
        {"allow": ["Bash(git log *)", "Bash(rtk frob *)"], "deny": ["Bash(curl *)"]},
        rtk=True,
        rewrites=("git",),
        dead=("frob",),
    )
    assert out["allow"] == ["Bash(rtk git log *)", "Bash(rtk frob *)"]
    assert out["deny"] == ["Bash(curl *)", "Bash(rtk curl *)"]
    assert codes == {"PERM_RTK", "RTK_DEAD_RULE", "PERM_RTK_TWIN", "PERM_NET_DENY"}


def test_required_deny_goes_before_the_exceptions(linter_module):
    out, codes = _optimize(
        linter_module, {"deny": ["Read(!.env.example)"]}, scope="project", required_deny=["Read(.env)", "Read(!b)"]
    )
    assert out["deny"] == ["Read(.env)", "Read(!.env.example)", "Read(!b)"]
    assert codes == {"PERM_MISSING_DENY"}


def test_a_lone_deny_string_becomes_one_rule(linter_module):
    """Red on base: the string was split into one-letter rules and the protection was lost."""
    out, codes = _optimize(linter_module, {"deny": "Read(./.env)", "ask": "Bash(make *)"})
    assert out == {"deny": ["Read(./.env)"], "ask": ["Bash(make *)"]}
    assert codes == {"PERM_SYNTAX"}


@pytest.mark.parametrize("value", ["Bash(rm *)", {"Bash": 1}, 7, True])
def test_a_malformed_allow_never_becomes_a_grant(linter_module, value):
    """Red on base: {"Bash": 1} became ["Bash"], an unrestricted allow rule."""
    out, codes = _optimize(linter_module, {"allow": value})
    assert out == {"allow": value}
    assert codes == {"PERM_SYNTAX"}


@pytest.mark.parametrize("key", ["deny", "ask"])
@pytest.mark.parametrize(
    ("rules", "kept"),
    [
        (["Bash(rm *)", "Bash(rm:*)"], ["Bash(rm *)"]),
        (["Read", "Read(*)"], ["Read"]),
        (["Bash(rm *)", "Bash(rm*)"], ["Bash(rm*)"]),
        (["Bash(rm x)", "Bash(rm:*)", "Bash(rm *)"], ["Bash(rm:*)"]),
        ({"Bash(rm *)": True}, ["Bash(rm *)"]),
    ],
)
def test_equivalent_rules_never_erase_each_other(linter_module, key, rules, kept):
    """Red on base: each rule was dropped because of the other, and the command was no longer denied."""
    out, _ = _optimize(linter_module, {key: rules})
    assert out == {key: kept}


def test_blank_rtk_rule_does_not_crash(linter_module):
    """Red on base: IndexError."""
    out, _ = _optimize(linter_module, {"allow": ["Bash(rtk \t*)"]})
    assert out == {"allow": ["Bash(rtk \t*)"]}


def test_guard_blocks_a_glued_wildcard(linter_module):
    """Red on base: "Bash(rm*)" (rmdir included) counted as covered by "Bash(rm *)"."""
    old, new = ({"permissions": {"allow": [rule]}} for rule in ("Bash(rm *)", "Bash(rm*)"))
    assert linter_module.settings_violations(old, new)
