"""INSTR_CROSS_TOOL_COPY: CLAUDE.md and AGENTS.md holding the same lines with no import between them."""

from __future__ import annotations

from prism_ai_lint.cross_tool_duplicate_checker import CrossToolDuplicateChecker
from prism_ai_lint.import_overlap_checker import ImportOverlapChecker

BLOCK = "\n".join(f"- Rule number {i}: keep the configuration tight and documented" for i in range(8)) + "\n"


def _findings(m, repo, code="INSTR_CROSS_TOOL_COPY"):
    rep = m.Report()
    CrossToolDuplicateChecker(ImportOverlapChecker()).check_repo(repo, m.load_policy(None, [repo]), rep)
    return [f for f in rep.findings if f.code == code]


def test_copies_without_import_are_reported(linter_module, tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Project\n\n" + BLOCK)
    (tmp_path / "CLAUDE.md").write_text("# Project\n\n" + BLOCK)
    found = _findings(linter_module, tmp_path)
    assert [f.level for f in found] == ["info"]
    assert found[0].path.endswith("CLAUDE.md")
    assert "8 lines" in found[0].message and "@AGENTS.md" in found[0].message


def test_pair_linked_by_an_import_is_left_to_import_overlap(linter_module, tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Project\n\n" + BLOCK)
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n\n" + BLOCK)
    assert _findings(linter_module, tmp_path) == []
    assert len(_findings(linter_module, tmp_path, "INSTR_IMPORT_OVERLAP")) == 1


def test_few_shared_lines_are_normal(linter_module, tmp_path):
    two = "\n".join(BLOCK.splitlines()[:2]) + "\n"
    (tmp_path / "AGENTS.md").write_text("# Project\n\n" + two)
    (tmp_path / "CLAUDE.md").write_text("# Project\n\n" + two)
    assert _findings(linter_module, tmp_path) == []


def test_single_file_is_clean(linter_module, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# Project\n\n" + BLOCK)
    assert _findings(linter_module, tmp_path) == []


def test_finding_has_an_explanation(linter_module):
    assert "INSTR_CROSS_TOOL_COPY" in linter_module.HINTS
