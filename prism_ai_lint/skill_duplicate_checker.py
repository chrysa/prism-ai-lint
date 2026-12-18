"""SKILL_REPEATS_INSTRUCTIONS and DESCRIPTION_DUPLICATE: copies between project skills, subagents and instructions (CTX-002)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from prism_ai_lint._markup import frontmatter_of, split_frontmatter
from prism_ai_lint._runtime import read_text
from prism_ai_lint.import_overlap_checker import ImportOverlapChecker


class SkillDuplicateChecker:
    """Report project skills and subagents that copy text the agent already has.

    - A SKILL.md body that repeats lines of the always-loaded instruction files (`CLAUDE.md`,
      `AGENTS.md` and what they import) pays those lines again each time the skill loads, and the two
      copies drift.
    - Two skills or subagents with the same description cost listing tokens on every turn and leave
      the model no way to choose between them.

    Exact lines only (same rules as INSTR_IMPORT_OVERLAP), no similarity threshold. Report only.
    MCP tool descriptions are not checked: they come from the running server, not from a file.
    """

    INSTRUCTION_FILES = ("CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md")
    MIN_SHARED = 5
    MIN_DESCRIPTION = 20  # shorter descriptions ("Helper", "Run tests") are too generic to judge

    def __init__(self, overlap: ImportOverlapChecker) -> None:
        self._overlap = overlap

    def _instruction_lines(self, repo: Path) -> set[str]:
        lines: set[str] = set()
        for rel in self.INSTRUCTION_FILES:
            path = repo / rel
            if not path.is_file():
                continue
            texts = [read_text(path) or ""] + [
                text for _, text in self._overlap._imported(path, repo, 1, {path.resolve()})
            ]
            for text in texts:
                lines |= self._overlap._lines(text)
        return lines

    @staticmethod
    def _body(path: Path) -> str:
        text = read_text(path) or ""
        meta, _ = split_frontmatter(text)
        if meta is None:
            return text
        end = text.find("\n---", text.find("---") + 3)
        return text[end + 4 :] if end >= 0 else text

    def _check_skill_bodies(self, repo: Path, skills: list[Path], min_len: int, rep: Any) -> None:
        loaded = {line for line in self._instruction_lines(repo) if len(line) >= min_len}
        if not loaded:
            return
        for skill in skills:
            shared = self._overlap._lines(self._body(skill)) & loaded
            if len(shared) >= self.MIN_SHARED:
                rep.add(
                    "info",
                    "SKILL_REPEATS_INSTRUCTIONS",
                    skill,
                    f"{len(shared)} lines already in the always-loaded instructions: the skill pays them again "
                    "when it loads and the copies drift; keep them in one place",
                )

    @staticmethod
    def _label(path: Path) -> str:
        return path.parent.name if path.name == "SKILL.md" else path.stem

    def _check_descriptions(self, files: list[Path], rep: Any) -> None:
        first: dict[str, Path] = {}
        for path in files:
            desc = " ".join(frontmatter_of(path).get("description", "").lower().split())
            if len(desc) < self.MIN_DESCRIPTION:
                continue
            if desc in first:
                rep.add(
                    "info",
                    "DESCRIPTION_DUPLICATE",
                    path,
                    f"same description as {self._label(first[desc])}: "
                    "both are listed every turn and the model cannot tell them apart; merge them or reword one",
                )
            else:
                first[desc] = path

    def check_repo(self, repo: Path, policy: dict, rep: Any) -> None:
        dot = repo / ".claude"
        if not dot.is_dir():
            return
        skills = sorted(p for p in dot.glob("skills/*/SKILL.md") if "synced" not in p.parts)
        agents = sorted(dot.glob("agents/*.md"))
        min_len = int(policy["instructions"].get("min_duplicate_line_len", 30))
        self._check_skill_bodies(repo, skills, min_len, rep)
        self._check_descriptions(skills + agents, rep)
