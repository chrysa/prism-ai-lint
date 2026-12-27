"""Find Anthropic API keys left in the files of a repository."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path

from prism_ai_lint._runtime import is_ignored, is_tracked, read_text
from prism_ai_lint.report import Report


class ApiKeyScanner:
    """Report real-looking keys (`API_KEY_LEAK`), not placeholders; the key itself is never printed."""

    KEY_RE = re.compile(r"sk-ant-(?:api|admin|oat)\d{2}-[A-Za-z0-9_-]{20,}")
    # A match is a real leak only if it looks random. Doc examples and CI fixtures use
    # obvious placeholders (XXXX, sequential ABCDEFGHIJ / 1234567890, the words
    # example/fake/test/redacted) or carry an explicit `claude-secret-ok` allow marker.
    PLACEHOLDER_RE = re.compile(
        r"XXXX|ABCDEFGHIJ|0123456789|1234567890|example|fake|dummy|redact|placeholder|your[-_]?key|test[-_]?key",
        re.I,
    )
    ALLOW_MARKER = "claude-secret-ok"
    SKIPPED_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".cache"})
    MAX_BYTES = 1_000_000

    @classmethod
    def find(cls, text: str) -> str | None:
        """The first key that is neither a placeholder nor allow-marked, or None."""
        for line in text.splitlines():
            m = cls.KEY_RE.search(line)
            if m and not cls._is_placeholder(line):  # judged on the whole line, once
                return m.group(0)
        return None

    @classmethod
    def _is_placeholder(cls, line: str) -> bool:
        return cls.ALLOW_MARKER in line or bool(cls.PLACEHOLDER_RE.search(line))

    @classmethod
    def check_repo(cls, repo: Path, rep: Report) -> None:
        for p in cls._files(repo):
            text = read_text(p)
            if not text or not cls.find(text):
                continue
            rel = str(p.relative_to(repo))
            versioned = (repo / ".git").exists()
            tracked = versioned and is_tracked(repo, rel)
            ignored = versioned and is_ignored(repo, rel)
            level = "error" if tracked or not ignored else "warn"
            suffix = " (committed: rotate it)" if tracked else ""
            rep.add(level, "API_KEY_LEAK", p, "Anthropic API key in file" + suffix)

    @classmethod
    def _files(cls, repo: Path) -> Iterator[Path]:
        for dirpath, dirnames, filenames in os.walk(repo):
            in_claude_dir = Path(dirpath).name == ".claude"
            dirnames[:] = [
                d for d in dirnames if d not in cls.SKIPPED_DIRS and not (d == "worktrees" and in_claude_dir)
            ]
            for name in filenames:
                p = Path(dirpath) / name
                try:
                    if p.stat().st_size > cls.MAX_BYTES:
                        continue
                except OSError:
                    continue
                yield p
