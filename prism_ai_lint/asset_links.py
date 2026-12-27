"""Skill, agent and command files that Claude Code loads although their real path is outside a config folder."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path


class AssetLinks:
    """Entries of the config folders that are symlinks, and the source folders of plugins."""

    KINDS = ("skills", "agents", "commands")

    def __init__(self, config_folders: list[Path]) -> None:
        self._config_folders = config_folders

    @cached_property
    def targets(self) -> set[str]:
        """Real path, in lower case, of each direct symlink under skills/, agents/ and commands/."""
        out = set()
        for folder in dict.fromkeys(self._config_folders):
            for kind in self.KINDS:
                try:
                    links = [entry for entry in (folder / kind).iterdir() if entry.is_symlink()]
                except OSError:  # absent or unreadable: Claude Code loads nothing from it either
                    continue
                out |= {real for link in links if (real := self._real(link))}
        return out

    @staticmethod
    def _real(link: Path) -> str:
        try:
            return link.resolve().as_posix().casefold()
        except (OSError, RuntimeError):  # a loop of links loads nothing
            return ""

    def covers(self, path: Path) -> bool:
        return any(p.as_posix().casefold() in self.targets for p in (path, *path.parents)) or self._in_plugin(path)

    def _in_plugin(self, path: Path) -> bool:
        return any(p.name.casefold() in self.KINDS and (p.parent / ".claude-plugin").is_dir() for p in path.parents)
