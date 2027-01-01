"""The folders a run may write into (SEC-01, D-051)."""

from __future__ import annotations

import os
from pathlib import Path

from prism_ai_lint._runtime import config_dir, state
from prism_ai_lint.codex_layer import CodexLayer
from prism_ai_lint.link_steps import LinkSteps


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
    def _holder(path: Path, roots: list[Path]) -> Path | None:
        """The root that path names, links not followed. The innermost one counts: a home folder can be a
        repository, and holds the config folders."""
        places = {os.path.abspath(root): root for root in roots}
        here = Path(os.path.abspath(path))
        return next((places[str(place)] for place in (here, *here.parents) if str(place) in places), None)

    @staticmethod
    def _shipped_by(link: Path, home: Path | None, roots: list[Path]) -> Path | None:
        """The repository that holds link, scanned or not. None when the user made link: it lies in a config folder
        of the user, outside every repository cloned there, or in no repository at all."""
        personal = (config_dir().resolve(), CodexLayer.home().resolve())
        for folder in link.parents:
            if folder in personal:
                return None
            if folder == home or (folder / ".git").exists():
                return folder
        scanned = {root.resolve() for root in roots}  # last: with many roots, this is the slow part
        return next((folder for folder in link.parents if folder in scanned), None)

    @classmethod
    def refusal(cls, path: Path, roots: list[Path], owner: Path | None = None) -> str | None:
        """Why path must not be written, or None when it may be. It must land in a root. A link of the user may lead
        from one root to another; a link that a repository ships must not leave that repository, and neither must
        a change that is made for one repository (owner)."""
        try:
            holder, whole = cls._holder(path, roots), path.absolute()
            home = holder.resolve() if holder else None
            if holder and home and whole.is_relative_to(holder):  # the user chose the way to a root, links included
                whole = home / whole.relative_to(holder)
            *links, target = LinkSteps.of(whole)
            at_home = home is not None and target.is_relative_to(home)  # nearly always: the other roots do not matter
            if not at_home and not any(target.is_relative_to(root.resolve()) for root in roots):
                return f"resolves to {target}, outside the scanned folders; not written"
            bounds = [owner.resolve() if owner else None, *(cls._shipped_by(link, home, roots) for link in links)]
            if not all(bound is None or target.is_relative_to(bound) for bound in bounds):
                return f"resolves to {target}, outside its own repository; not written"
            if target.is_file() and target.stat().st_nlink > 1 and cls._shipped_by(target, home, roots):
                return "has several hard links, so another file would change as well; not written"
            return None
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
