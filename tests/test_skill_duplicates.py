"""SKILL_REPEATS_INSTRUCTIONS and DESCRIPTION_DUPLICATE: project skills and subagents copying known text."""

from __future__ import annotations

from prism_ai_lint.import_overlap_checker import ImportOverlapChecker
from prism_ai_lint.skill_duplicate_checker import SkillDuplicateChecker

BLOCK = "\n".join(f"- Rule number {i}: keep the configuration tight and documented" for i in range(6)) + "\n"
DESC = "Run the release checklist and publish the changelog for this project"


def _codes(m, repo):
    rep = m.Report()
    SkillDuplicateChecker(ImportOverlapChecker()).check_repo(repo, m.load_policy(None, [repo]), rep)
    return [(f.code, f.level, f.path) for f in rep.findings]


def _skill(repo, name, body, desc=DESC):
    d = repo / ".claude" / "skills" / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n{body}")
    return d / "SKILL.md"


def test_skill_repeating_claude_md_is_reported(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# Project\n\n" + BLOCK)
    sk = _skill(tmp_path, "release", "# Release\n\n" + BLOCK)
    assert _codes(linter_module, tmp_path) == [("SKILL_REPEATS_INSTRUCTIONS", "info", str(sk))]


def test_lines_from_an_imported_file_count(linter_module, tmp_path):
    (tmp_path / "AGENTS.md").write_text(BLOCK)
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n")
    _skill(tmp_path, "release", BLOCK)
    assert [c[0] for c in _codes(linter_module, tmp_path)] == ["SKILL_REPEATS_INSTRUCTIONS"]


def test_skill_with_its_own_text_is_clean(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# Project\n\n" + BLOCK)
    _skill(tmp_path, "release", "# Release\n\n- Tag the commit, then push the tag to start the publish job.\n")
    assert _codes(linter_module, tmp_path) == []


def test_same_description_on_a_skill_and_a_subagent(linter_module, tmp_path):
    _skill(tmp_path, "release", "Steps.\n")
    agents = tmp_path / ".claude" / "agents"
    agents.mkdir()
    (agents / "releaser.md").write_text(f"---\nname: releaser\ndescription: {DESC.upper()}\n---\nBody\n")
    found = _codes(linter_module, tmp_path)
    assert found == [("DESCRIPTION_DUPLICATE", "info", str(agents / "releaser.md"))]


def test_short_generic_descriptions_are_ignored(linter_module, tmp_path):
    _skill(tmp_path, "a", "x\n", desc="Run tests")
    _skill(tmp_path, "b", "y\n", desc="Run tests")
    assert _codes(linter_module, tmp_path) == []


def test_findings_have_explanations(linter_module):
    assert {"SKILL_REPEATS_INSTRUCTIONS", "DESCRIPTION_DUPLICATE"} <= set(linter_module.HINTS)
