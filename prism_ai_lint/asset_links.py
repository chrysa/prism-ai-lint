"""Skill, agent and command files that Claude Code loads although their real path is outside a config folder."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from functools import cached_property
from pathlib import Path


class AssetLinks:
    """Entries of the config folders that are symlinks, and the source folders of plugins."""

    KINDS = ("skills", "agents", "commands")
    MAX_DEPTH = 3  # skills/<group>/<name>/SKILL.md
    MAX_BASES = 8  # folders kept while following `cd a && cd b`
    SHELL_SPLIT_RE = re.compile(r"[\s;&|'\"<>()=`]+")
    CD_RE = re.compile(r"(?:^|[\s;&|(])(?:cd|pushd|-C)\s+[\"']?([^\s;&|'\"()]+)")

    def __init__(self, config_folders: list[Path]) -> None:
        self._config_folders = config_folders

    @cached_property
    def targets(self) -> set[str]:
        """Real path, in lower case, of each symlink under skills/, agents/ and commands/, and of these folders
        themselves when they are reached through one."""
        out = set()
        for folder in dict.fromkeys(self._config_folders):
            for kind in self.KINDS:
                root = folder / kind
                if not root.is_dir():
                    continue
                if (real := self._real(root)) != Path(os.path.abspath(root)).as_posix().casefold():
                    out.add(real)
                out |= {real for link in self._links_under(root) if (real := self._real(link))}
        return out

    def _links_under(self, root: Path) -> Iterator[Path]:
        for base, folders, files in os.walk(root):  # does not enter linked folders
            here = Path(base)
            yield from (p for name in (*folders, *files) if (p := here / name).is_symlink())
            if len(here.relative_to(root).parts) >= self.MAX_DEPTH:
                folders.clear()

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

    def named_in(self, command: str, cwd: Path) -> bool:
        """True when a shell command names a covered Markdown file or folder, from cwd or from a folder it enters."""
        text = re.sub(r"(?<![\w/])~(?=/)|\$\{HOME\}|\$HOME\b", lambda _: Path.home().as_posix(), command)
        bases = [cwd]
        for folder in self.CD_RE.findall(text):
            bases += [base / folder for base in bases[-self.MAX_BASES :]]
        words = {w for w in self.SHELL_SPLIT_RE.split(text) if w and not w.startswith("-")}
        return any(self._word_covered(base, word) for word in words for base in dict.fromkeys(bases))

    def _word_covered(self, base: Path, word: str) -> bool:
        path = base / word
        if any(c in path.name for c in "*?[{"):
            path = path.parent
        elif path.suffix.casefold() not in ("", ".md"):
            return False  # a script or a data file grants nothing
        try:
            real = path.resolve()
        except (OSError, RuntimeError, ValueError):
            return False
        holds = f"{real.as_posix().casefold()}/"
        parent = real.name.casefold() in self.KINDS and any(t.rpartition("/")[0] + "/" == holds for t in self.targets)
        return parent or self.covers(real) or self._in_plugin(real / "x")
