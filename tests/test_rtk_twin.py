"""rtk_twin: the rtk-prefixed twin of a Bash rule, never built for a rule whose first token is a path."""

from __future__ import annotations

import pytest

from prism_ai_lint._engine import rtk_twin


@pytest.mark.parametrize(
    ("rule", "twin"),
    [
        ("Bash(git push *)", "Bash(rtk git push *)"),
        ("Bash(rtk git push *)", "Bash(git push *)"),
        ("Bash(git push:*)", "Bash(rtk git push:*)"),
    ],
)
def test_command_rules_get_their_twin(rule, twin):
    assert rtk_twin(rule, []) == twin


@pytest.mark.parametrize(
    "rule",
    ["Bash(~/.ssh/**)", "Bash(~/.kube/**)", "Bash(./scripts/deploy.sh)", "Bash(/usr/bin/env *)", "Bash(bin/run *)"],
)
def test_path_rules_get_no_twin(rule):
    assert rtk_twin(rule, []) is None


def test_exempt_and_non_bash_rules_get_no_twin():
    assert rtk_twin("Bash(rtk-only *)", ["rtk-only"]) is None
    assert rtk_twin("Read(~/.ssh/**)", []) is None
