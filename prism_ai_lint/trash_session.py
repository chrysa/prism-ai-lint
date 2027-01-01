"""What a review session removed (-i), and its way back (--restore)."""

from __future__ import annotations

import filecmp
import os
import shutil
from contextlib import suppress
from operator import attrgetter
from pathlib import Path


class TrashSession:
    """The folder of one session. Its own files are at the top; a removed item is below, under the full path it had."""

    BACK, SAME, LEFT = "back", "same", "left"  # what became of an item
    CACHES = ("prism-ai-lint", "ai-lint")  # an older build had another name

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.outcomes: list[tuple[str, Path, str]] = []  # (what became of it, its place, why it stays)

    @classmethod
    def folders(cls) -> list[Path]:
        """The folders of all sessions, the latest one last: their names are timestamps."""
        caches = [Path(os.path.expanduser(f"~/.cache/{name}/trash")) for name in cls.CACHES]
        found = (folder for cache in caches if cache.is_dir() for folder in cache.iterdir() if folder.is_dir())
        return sorted(found, key=attrgetter("name"))

    def is_empty(self) -> bool:
        kept = (path for path in self.folder.rglob("*") if path.is_file() or path.is_symlink())
        return all(path.parent == self.folder for path in kept)

    def give_back(self) -> None:
        """Move each item back to its place, never over something and never through a link."""
        for entry in sorted(self.folder.iterdir()):
            if self._is_folder(entry):
                self._give_back(entry, Path("/", entry.name))

    def _give_back(self, kept: Path, place: Path) -> None:
        try:
            if self._is_folder(kept) and self._is_folder(place):
                for entry in sorted(kept.iterdir()):
                    self._give_back(entry, place / entry.name)
                with suppress(OSError):
                    kept.rmdir()  # what stayed in the trash keeps its folder
            elif self._loops(kept, place):
                self._left(place, "un lien mènerait à lui-même")
            elif not os.path.lexists(place):
                shutil.move(kept, place)
                self.outcomes.append((self.BACK, place, ""))
            elif self._same(kept, place):
                self.outcomes.append((self.SAME, place, ""))
            else:
                self._left(place, "autre chose s'y trouve")
        except OSError as error:
            self._left(place, str(error))

    def _left(self, place: Path, why: str) -> None:
        self.outcomes.append((self.LEFT, place, why))

    @staticmethod
    def _loops(kept: Path, place: Path) -> bool:
        """Whether a link would lead to itself: an older version stored a removed link under the path of its target."""
        links = (path for path in (kept, *kept.rglob("*")) if path.is_symlink())
        return any(link.readlink() == place / link.relative_to(kept) for link in links)

    @staticmethod
    def _is_folder(path: Path) -> bool:
        return os.path.isdir(path) and not os.path.islink(path)

    @staticmethod
    def _same(one: Path, other: Path) -> bool:
        if one.is_symlink() or other.is_symlink():
            return one.is_symlink() and other.is_symlink() and one.readlink() == other.readlink()
        return one.is_file() and other.is_file() and filecmp.cmp(one, other, shallow=False)
