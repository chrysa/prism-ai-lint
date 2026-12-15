"""INSTR_CONTRADICTION: an always-loaded directive and its exact opposite."""

from __future__ import annotations

from prism_ai_lint.contradiction_checker import ContradictionChecker
from prism_ai_lint.import_overlap_checker import ImportOverlapChecker


def _found(m, repo):
    rep = m.Report()
    ContradictionChecker(ImportOverlapChecker()).check_repo(repo, m.load_policy(None, [repo]), rep)
    return [f for f in rep.findings if f.code == "INSTR_CONTRADICTION"]


def test_opposite_directives_across_files_are_reported(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# Rules\n\n- Always use pnpm for installs.\n")
    (tmp_path / "AGENTS.md").write_text("# Rules\n\n- Never use pnpm for installs.\n")
    found = _found(linter_module, tmp_path)
    assert [f.level for f in found] == ["info"]
    assert found[0].path.endswith("AGENTS.md")
    assert "CLAUDE.md" in found[0].message


def test_bare_imperative_and_do_not_in_rules(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("- Squash merge pull requests\n")
    rules = tmp_path / ".claude" / "rules"
    rules.mkdir(parents=True)
    (rules / "git.md").write_text("# Git\n\n1. Do not squash merge pull requests.\n")
    assert len(_found(linter_module, tmp_path)) == 1


def test_avoid_using_matches_use(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("- Use global fixtures in tests\n- Avoid using global fixtures in tests\n")
    assert len(_found(linter_module, tmp_path)) == 1


def test_path_scoped_rule_is_not_always_loaded(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("- Use tabs for indentation\n")
    rules = tmp_path / ".claude" / "rules"
    rules.mkdir(parents=True)
    (rules / "make.md").write_text("---\npaths: Makefile\n---\n- Never use tabs for indentation\n")
    assert _found(linter_module, tmp_path) == []


def test_rephrased_or_short_or_code_lines_are_not_judged(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text(
        "- Use pnpm\n- Never use npm or yarn\n- Commit\n- Never commit\n```\nnever run make deploy\n```\n- Run make deploy\n"
    )
    assert _found(linter_module, tmp_path) == []


def test_finding_has_an_explanation(linter_module):
    assert "INSTR_CONTRADICTION" in linter_module.HINTS
