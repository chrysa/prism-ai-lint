"""SKILL_NO_SUPPORT_FILES: a long SKILL.md that references no other file of its skill directory."""

from __future__ import annotations

from prism_ai_lint.instruction_checker import InstructionChecker
from prism_ai_lint.report import Report
from prism_ai_lint.skill_agent_checker import SkillAgentChecker


def _skill(tmp_path, body_lines: int, extra: str = "", files: dict[str, str] | None = None):
    d = tmp_path / "demo"
    d.mkdir()
    body = "\n".join(f"- step {i}" for i in range(body_lines))
    (d / "SKILL.md").write_text(f"---\nname: demo\ndescription: Demo skill.\n---\n{body}\n{extra}", encoding="utf-8")
    for rel, text in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    return d


def _codes(linter_module, tmp_path, d) -> list[str]:
    rep = Report()
    SkillAgentChecker(InstructionChecker()).check_skill(d, linter_module.load_policy(None, [tmp_path]), rep)
    return [f.code for f in rep.findings]


def test_long_skill_without_support_file_is_reported(linter_module, tmp_path):
    codes = _codes(linter_module, tmp_path, _skill(tmp_path, 300))
    assert "SKILL_NO_SUPPORT_FILES" in codes
    assert "SKILL_LONG" not in codes


def test_referenced_support_file_silences_it(linter_module, tmp_path):
    d = _skill(tmp_path, 300, "See references/api.md for the details.", {"references/api.md": "api\n"})
    assert "SKILL_NO_SUPPORT_FILES" not in _codes(linter_module, tmp_path, d)


def test_unreferenced_support_file_does_not_count(linter_module, tmp_path):
    d = _skill(tmp_path, 300, files={"references/api.md": "api\n"})
    assert "SKILL_NO_SUPPORT_FILES" in _codes(linter_module, tmp_path, d)


def test_short_skill_is_not_reported(linter_module, tmp_path):
    assert "SKILL_NO_SUPPORT_FILES" not in _codes(linter_module, tmp_path, _skill(tmp_path, 50))


def test_over_the_hard_limit_only_skill_long(linter_module, tmp_path):
    codes = _codes(linter_module, tmp_path, _skill(tmp_path, 600))
    assert "SKILL_LONG" in codes
    assert "SKILL_NO_SUPPORT_FILES" not in codes
