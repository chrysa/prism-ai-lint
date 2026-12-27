"""IMPORT_CYCLE: instruction files that @import each other, reported once per loop."""

from __future__ import annotations

import copy

from prism_ai_lint import _engine
from prism_ai_lint.instruction_checker import InstructionChecker
from prism_ai_lint.report import Report


def _check(tmp_path, files: dict[str, str]) -> list:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    entry = tmp_path / "CLAUDE.md"
    rep = Report()
    policy = copy.deepcopy(_engine.DEFAULT_POLICY)
    InstructionChecker().check_imports(entry, entry.read_text(encoding="utf-8"), rep, policy, tmp_path)
    return rep.findings


def _cycles(findings: list) -> list:
    return [f for f in findings if f.code == "IMPORT_CYCLE"]


def test_two_files_importing_each_other(tmp_path):
    findings = _check(tmp_path, {"CLAUDE.md": "@AGENTS.md\n", "AGENTS.md": "@CLAUDE.md\n"})
    hits = _cycles(findings)
    assert [f.level for f in hits] == ["warn"]
    assert "CLAUDE.md -> AGENTS.md -> CLAUDE.md" in hits[0].message


def test_longer_loop_names_every_file(tmp_path):
    files = {"CLAUDE.md": "@a.md\n", "a.md": "@b.md\n", "b.md": "@a.md\n"}
    hits = _cycles(_check(tmp_path, files))
    assert len(hits) == 1
    assert "a.md -> b.md -> a.md" in hits[0].message


def test_self_import(tmp_path):
    assert len(_cycles(_check(tmp_path, {"CLAUDE.md": "@CLAUDE.md\n"}))) == 1


def test_shared_import_is_not_a_cycle(tmp_path):
    files = {"CLAUDE.md": "@a.md\n@b.md\n", "a.md": "@shared.md\n", "b.md": "@shared.md\n", "shared.md": "text\n"}
    assert not _cycles(_check(tmp_path, files))
