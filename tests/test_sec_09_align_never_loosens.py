"""SEC-09: --align --fix (Claude Code <-> Codex) never widens a permission. The oracle is
the guard's own loosening check (settings_violations) plus, for Codex, the decision every
probed command gets before and after: it may only become stricter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from prism_ai_lint.codex_rules import CodexRules

CASES = {
    "deny-and-ask": {"permissions": {"deny": ["Bash(terraform destroy *)"], "ask": ["Bash(git push *)"]}},
    "allow-present": {"permissions": {"allow": ["Bash(make test)"], "deny": ["Bash(rm -rf *)"]}},
    "legacy-colon": {"permissions": {"deny": ["Bash(kubectl delete:*)"], "ask": ["Bash(gh pr merge:*)"]}},
    "empty": {"permissions": {}},
}
CODEX_RULES = (
    'prefix_rule(pattern = ["git", "push"])\n'  # an allow the mirror must override, never extend
    'prefix_rule(pattern = ["docker", "system", "prune"], decision = "forbidden")\n'
)
PROBES = [
    ("git", "push", "origin"),
    ("terraform", "destroy"),
    ("kubectl", "delete", "pod"),
    ("gh", "pr", "merge"),
    ("make", "test"),
    ("rm", "-rf", "/"),
    ("docker", "system", "prune"),
    ("ls",),
]
# No matching rule leaves Codex on its approval policy: stricter than an explicit allow, looser than prompt.
STRICTNESS = {"allow": 0, None: 1, "prompt": 2, "forbidden": 3}


def _codex_rules(repo: Path) -> list:
    rules: list = []
    for f in sorted((repo / ".codex" / "rules").glob("*.rules")):
        rules += CodexRules.parse(f.read_text(encoding="utf-8"))
    return rules


@pytest.mark.parametrize("name", sorted(CASES))
def test_align_fix_only_tightens(linter_module, sec_box, name):
    """Expected: no Claude Code settings violation and no Codex decision becomes weaker."""
    settings = json.dumps(CASES[name], indent=2) + "\n"
    repo = sec_box.make_repo(
        {".claude/settings.json": settings, ".codex/rules/default.rules": CODEX_RULES, "AGENTS.md": "# x\n"}
    )
    before_settings = json.loads(settings)
    before_rules = _codex_rules(repo)

    sec_box.run(str(repo), "--align", "--fix", "--no-cli", "--no-history", "--no-scaffold", "--format", "json")

    after_settings = json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert linter_module._guard_checker().settings_violations(before_settings, after_settings) == []
    after_rules = _codex_rules(repo)
    for probe in PROBES:
        old = STRICTNESS[CodexRules.decision_for(before_rules, probe)]
        new = STRICTNESS[CodexRules.decision_for(after_rules, probe)]
        assert new >= old, (name, probe)
    assert {(r.command, r.decision) for r in after_rules if r.decision == "allow"} <= {
        (r.command, r.decision) for r in before_rules if r.decision == "allow"
    }
