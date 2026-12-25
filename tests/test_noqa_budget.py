"""Lint suppressions in the package only go down: lower BUDGET when you remove some, never raise it."""

from __future__ import annotations

import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "prism_ai_lint"
BUDGET = 122


def test_suppressions_match_the_budget():
    count = sum(len(re.findall(r"#\s*noqa\b", p.read_text(encoding="utf-8"))) for p in PACKAGE.rglob("*.py"))
    assert count <= BUDGET, f"{count} noqa comments, budget {BUDGET}: split the function instead"
    assert count == BUDGET, f"{count} noqa comments: lower BUDGET to {count}"
