"""INSTR_CROSS_TOOL_COPY: CLAUDE.md and AGENTS.md carrying the same lines with no import between them (CTX-002)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from prism_ai_lint._runtime import read_text
from prism_ai_lint.import_overlap_checker import ImportOverlapChecker


class CrossToolDuplicateChecker:
    """Report project instruction files for different tools that hold copies of the same lines.

    Claude Code reads `CLAUDE.md`, Codex and other tools read `AGENTS.md`. When neither imports the
    other, each session pays for its own file only, so the copy costs no tokens; it costs upkeep: the
    two copies drift and the agents end up with different rules. The usual fix is to keep the shared
    text in `AGENTS.md` and import it from `CLAUDE.md` (`@AGENTS.md`). A pair already linked by an import
    is left to INSTR_IMPORT_OVERLAP, which `check_repo` runs first. Report only.
    """

    PAIRS = (("CLAUDE.md", "AGENTS.md"), (".claude/CLAUDE.md", "AGENTS.md"))
    MIN_SHARED = 5  # same floor as INSTR_IMPORT_OVERLAP: a few common lines are normal

    def __init__(self, overlap: ImportOverlapChecker) -> None:
        self._overlap = overlap

    def _imports(self, path: Path, other: Path, repo: Path) -> bool:
        return any(target == other.resolve() for target, _ in self._overlap._imported(path, repo, 1, {path.resolve()}))

    def check_repo(self, repo: Path, policy: dict, rep: Any) -> None:
        self._overlap.check_repo(repo, policy, rep)
        min_len = int(policy["instructions"].get("min_duplicate_line_len", 30))
        for claude_rel, agents_rel in self.PAIRS:
            claude, agents = repo / claude_rel, repo / agents_rel
            if not (claude.is_file() and agents.is_file()) or claude.is_symlink() or agents.is_symlink():
                continue
            if self._imports(claude, agents, repo) or self._imports(agents, claude, repo):
                continue
            shared = self._overlap._lines(read_text(claude) or "") & self._overlap._lines(read_text(agents) or "")
            significant = [line for line in shared if len(line) >= min_len]
            if len(significant) < self.MIN_SHARED:
                continue
            rep.add(
                "info",
                "INSTR_CROSS_TOOL_COPY",
                claude,
                f"{len(significant)} lines copied in {agents_rel} with no import between them: the copies drift; "
                f"keep them in {agents_rel} and import it (@{agents_rel})",
            )
