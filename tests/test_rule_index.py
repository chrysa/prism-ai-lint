"""RuleIndex: same answers as comparing every pair, in near linear time."""

from __future__ import annotations

import itertools
import random
import time
from pathlib import Path

import pytest

from prism_ai_lint.permission_optimizer import PermissionOptimizer
from prism_ai_lint.permission_rule import PermissionRule
from prism_ai_lint.report import Report
from prism_ai_lint.rule_index import RuleIndex

SPECS = (
    "",
    "*",
    ":*",
    "rm",
    "rm *",
    "rm:*",
    "rm*",
    "rm -rf *",
    "rm -rf:*",
    "rmdir *",
    "r*",
    "* rm",
    "rm * x *",
    " rm * ",
)
TOOLS = ("Bash", "PowerShell", "Read", "mcp__a", "mcp__a__b")
RULES = [
    *TOOLS,
    "mcp__*",
    "mcp__a*",
    "mcp__a__*",
    "mcp__a__b*",
    "mcp__a__b__c",
    "mcp__ab__c",
    "not a rule (",
    *(f"{tool}({spec})" for tool, spec in itertools.product(TOOLS, SPECS)),
]
MAX_SECONDS = 5  # comparing every pair: minutes


def _first(rules, rule, or_equal):
    return next((r for r in rules if (or_equal and r == rule) or PermissionRule.covers(r, rule)), None)


@pytest.mark.parametrize("or_equal", [False, True])
def test_same_answer_as_a_full_comparison(or_equal):
    rng = random.Random(7)
    for _ in range(300):
        rules = rng.choices(RULES, k=12)
        index, left = RuleIndex(rules), list(rules)
        for gone in rng.sample(rules, 3):
            if gone in left:
                index.discard(gone)
                left.remove(gone)
        for rule in RULES:
            assert index.first_cover(rule, or_equal) == _first(left, rule, or_equal), (left, rule)


def test_every_pair():
    for a, b in itertools.product(RULES, RULES):
        assert (RuleIndex([a]).first_cover(b) is not None) is PermissionRule.covers(a, b), (a, b)


def test_a_large_settings_file_is_fast(linter_module):
    """Red on base: 4 times the time for twice the rules."""
    perms = {
        "allow": [f"Bash(tool{i} run)" for i in range(8000)],
        "ask": [f"Bash(ask{i} *)" for i in range(3000)],
        "deny": [f"Bash(bad{i} *)" for i in range(3000)],
    }
    policy = linter_module.load_policy(None, [])
    policy["permissions"].update(required_deny=[], require_rtk=False)
    start = time.process_time()
    out = PermissionOptimizer(policy, Path("s.json"), Report(), "user", bool, bool).optimize(perms, sandbox_on=True)
    assert time.process_time() - start < MAX_SECONDS
    assert out == perms
