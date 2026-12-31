"""The folders a run may write into (SEC-01, D-051)."""

from __future__ import annotations

import os
from pathlib import Path

from prism_ai_lint._runtime import config_dir, state
from prism_ai_lint.codex_layer import CodexLayer


class WriteScope:
    """Decide whether a path, symlinks followed, stays inside the scanned folders."""

    @staticmethod
    def roots(repos: list[Path]) -> list[Path]:
        """Folders a --fix run may write into: the scanned repositories, the Claude Code
        config dir and the Codex home (FIXER_POLICY: writes stay in the scanned scope)."""
        return [*repos, config_dir(), CodexLayer.home()]

    @staticmethod
    def is_within(path: Path, root: Path) -> bool:
        """True if path is inside root (both resolved), so a scan never writes outside it."""
        try:
            return path.resolve().is_relative_to(root.resolve())
        except (OSError, ValueError):
            return False

    @staticmethod
    def _own_repository(path: Path, roots: list[Path]) -> Path | None:
        """The scanned repository that path names, links not followed, or None for the folders of the user.
        The innermost root counts: a home folder can be a repository, and holds the config folders."""
        here = Path(os.path.abspath(path))
        holders = [root for root in roots if here.is_relative_to(os.path.abspath(root))]
        holder = max(holders, key=lambda root: len(Path(os.path.abspath(root)).parts), default=None)
        personal = {config_dir().resolve(), CodexLayer.home().resolve()}
        return None if holder is None or holder.resolve() in personal else holder

    @classmethod
    def refusal(cls, path: Path, roots: list[Path]) -> str | None:
        """Why path must not be written, or None when it may be. It must land in a root. A link of the user
        may lead from one root to another; a link that a repository ships must not leave that repository."""
        try:
            if not any(cls.is_within(path, r) for r in roots):
                return f"resolves to {path.resolve()}, outside the scanned folders; not written"
            repository = cls._own_repository(path, roots)
            if repository is None or cls.is_within(path, repository):
                return None
            return f"resolves to {path.resolve()}, outside its own repository; not written"
        except (OSError, RuntimeError):
            return "cannot resolve the path (symlink loop?); not written"

    @classmethod
    def ensure(cls, *paths: Path) -> None:
        """Raise OSError when an interactive write (-i, TUI) would land outside the run's write roots (D-051).
        Unset roots (a direct library call) are not checked."""
        if state.write_roots is None:
            return
        for path in paths:
            if why := cls.refusal(path, list(state.write_roots)):
                raise OSError(f"{path}: {why}")
