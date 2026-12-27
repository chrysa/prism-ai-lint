"""The folders a run may write into (SEC-01, D-051)."""

from __future__ import annotations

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

    @classmethod
    def refusal(cls, path: Path, roots: list[Path]) -> str | None:
        """Why path must not be written (it lands outside every root), or None when it may be."""
        if any(cls.is_within(path, r) for r in roots):
            return None
        try:
            real = path.resolve()
        except (OSError, RuntimeError):
            return "cannot resolve the path (symlink loop?); not written"
        return f"resolves to {real}, outside the scanned folders; not written"

    @classmethod
    def ensure(cls, *paths: Path) -> None:
        """Raise OSError when an interactive write (-i, TUI) would land outside the run's write roots (D-051).
        Unset roots (a direct library call) are not checked."""
        if state.write_roots is None:
            return
        for path in paths:
            if why := cls.refusal(path, list(state.write_roots)):
                raise OSError(f"{path}: {why}")
