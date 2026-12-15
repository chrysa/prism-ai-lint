"""INSTR_CONTRADICTION: one always-loaded directive and its exact opposite (CTX-001)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from prism_ai_lint._markup import frontmatter_of, strip_code, strip_html_comments
from prism_ai_lint._runtime import read_text
from prism_ai_lint.import_overlap_checker import ImportOverlapChecker


class ContradictionChecker:
    """Report a directive that an always-loaded instruction file states and another one forbids.

    Deterministic and narrow on purpose: a line is a directive when it starts with a polarity marker
    ("Always", "Never", "Do not", "Avoid"...) or a bare imperative. After the marker is removed, a
    positive and a negative directive must say exactly the same thing ("Use pnpm" / "Never use
    pnpm") to be reported. Rephrased contradictions are missed rather than guessed. Report only: which
    of the two wins is the owner's call.
    """

    ROOTS = ("CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md", "CLAUDE.local.md")
    NEGATIVE = ("do not ", "don't ", "dont ", "never ", "must not ", "mustn't ", "should not ", "shouldn't ", "avoid ")
    POSITIVE = ("always ", "must ", "should ", "do ")
    BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
    MIN_WORDS = 2  # "Never commit" / "Commit" is too short to tell what it is about

    def __init__(self, overlap: ImportOverlapChecker) -> None:
        self._overlap = overlap

    def _directive(self, line: str) -> tuple[bool, str] | None:
        """(is_positive, subject) of a directive line, None for anything else."""
        text = self.BULLET.sub("", line).strip().strip("*_").lower()
        text = re.sub(r"[.!;:]+$", "", text).strip()
        if not text or text.startswith(("#", ">", "|", "@")):
            return None
        positive = True
        for marker in self.NEGATIVE:
            if text.startswith(marker):
                positive, text = False, text[len(marker) :]
                break
        else:
            for marker in self.POSITIVE:
                if text.startswith(marker):
                    text = text[len(marker) :]
                    break
        if not positive and text.startswith("using "):  # "avoid using X" / "use X"
            text = "use " + text[len("using ") :]
        subject = " ".join(text.split())
        return (positive, subject) if len(subject.split()) >= self.MIN_WORDS else None

    def _files(self, repo: Path) -> list[Path]:
        files: list[Path] = []
        for rel in self.ROOTS:
            path = repo / rel
            if path.is_file():
                files.append(path)
                files += [target for target, _ in self._overlap._imported(path, repo, 1, {path.resolve()})]
        rules = repo / ".claude" / "rules"
        if rules.is_dir():
            files += [f for f in sorted(rules.rglob("*.md")) if "paths" not in frontmatter_of(f)]
        unique: dict[Path, Path] = {}
        for f in files:
            unique.setdefault(f.resolve(), f)
        return list(unique.values())

    def check_repo(self, repo: Path, policy: dict, rep: Any) -> None:
        seen: dict[tuple[bool, str], tuple[Path, str]] = {}
        reported: set[str] = set()
        for path in self._files(repo):
            for raw in strip_html_comments(strip_code(read_text(path) or "")).splitlines():
                directive = self._directive(raw)
                if directive is None:
                    continue
                positive, subject = directive
                other = seen.get((not positive, subject))
                if other and subject not in reported:
                    reported.add(subject)
                    where = other[0].relative_to(repo) if other[0].is_relative_to(repo) else other[0]
                    rep.add(
                        "info",
                        "INSTR_CONTRADICTION",
                        path,
                        f'"{raw.strip()[:80]}" contradicts "{other[1][:80]}" in {where}: the agent gets both '
                        "and picks one; keep the rule you mean",
                    )
                seen.setdefault(directive, (path, raw.strip()))
