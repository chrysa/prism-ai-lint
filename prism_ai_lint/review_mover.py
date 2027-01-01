"""Moves of the interactive review (-i)."""

from __future__ import annotations

import itertools
import os
import shutil
import stat
from collections.abc import Iterable, Mapping
from pathlib import Path

from prism_ai_lint._markup import slugify
from prism_ai_lint.review_change import ReviewChange


class ReviewMover(ReviewChange):
    """Move the items of one action: files, folders, or links, which are never followed."""

    @staticmethod
    def places(sources: Iterable[Path], folder: Path) -> dict[Path, Path]:
        """A free place in folder for each source: its own name, its parent's name in front, then a number."""
        moves: dict[Path, Path] = {}
        for source in sources:
            stem, suffix = (source.name, "") if source.is_dir() else (source.stem, source.suffix)
            names = itertools.chain(
                (source.name, f"{slugify(source.parent.name)}-{source.name}"),
                (f"{stem}-{number}{suffix}" for number in itertools.count(2)),
            )
            places = (folder / name for name in names)
            moves[source] = next(p for p in places if p not in moves.values() and not os.path.lexists(p))
        return moves

    @staticmethod
    def check_links(items: Iterable[Path]) -> None:
        """Raise OSError when a link among items, or inside one, would lead nowhere once they have moved."""
        items = [item.absolute() for item in items]
        for item in items:
            inside = item.rglob("*") if item.is_dir() and not item.is_symlink() else ()
            for link in (path for path in (item, *inside) if path.is_symlink()):
                to = link.readlink()
                target = Path(os.path.normpath(link.parent / to))
                if to.is_absolute():
                    lost = any(target.is_relative_to(moving) for moving in items)
                else:
                    lost = link == item or not target.is_relative_to(item)
                if lost:
                    kind = "link into what moves" if to.is_absolute() else "relative link"
                    raise OSError(f"{link} is a {kind}: it would lead nowhere; replace it by what it points to first")

    @classmethod
    def link_refusal(cls, items: Iterable[Path]) -> str | None:
        try:
            cls.check_links(items)
        except OSError as error:
            return str(error)
        return None

    def check(self, moves: Mapping[Path, Path]) -> None:
        """Raise OSError when one of the moves can not be made inside the scanned folders."""
        self.ensure(*moves.values())
        self._check_all(moves)

    def move(self, moves: Mapping[Path, Path]) -> None:
        """Move each source to its destination, inside the scanned folders."""
        self.ensure(*moves.values())
        self._run(moves)

    def trash(self, item: Path, trash_root: Path) -> None:
        """Take an item out of the scanned folders, into the session trash."""
        place = self.place(item)
        self._run({item: trash_root / place.relative_to(place.anchor)})

    def remove_emptied(self, folders: Iterable[Path], top: Path) -> None:
        """Remove the folders below top that hold nothing any more."""
        for emptied in folders:
            folder = emptied
            while top in folder.parents and folder.is_dir() and not any(folder.iterdir()):
                self.restore.make_again(folder.resolve(), stat.S_IMODE(folder.stat().st_mode))
                try:
                    folder.rmdir()
                except OSError:  # an empty folder that stays is harmless, and the items have moved
                    break
                folder = folder.parent

    def _check_all(self, moves: Mapping[Path, Path]) -> None:
        moving = [self.place(source) for source in moves]
        for source, destination in moves.items():
            self._check(source, destination, moving)

    def _run(self, moves: Mapping[Path, Path]) -> None:
        self._check_all(moves)
        for source, destination in moves.items():
            before, now = self.place(source), self.place(destination)
            self.restore.put_back(now, before, self.missing_folders(now))
            now.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(before, now)

    def _check(self, source: Path, destination: Path, moving: list[Path]) -> None:
        if not os.path.lexists(source):  # an earlier action of the review may have taken it
            raise FileNotFoundError(f"{source} is no longer there; run the review again")
        self.ensure(source.parent)  # a move changes the folder that holds the item, not what a link points to
        if os.path.lexists(destination):  # shutil.move would replace a file, or move into a folder
            raise FileExistsError(f"{destination} already exists")
        for place in (self.place(source), self.place(destination)):
            if holder := next((item for item in moving if item in place.parents), None):
                raise OSError(f"{place} is inside {holder}, which moves as well")
        nearest = self.nearest_folder(destination)
        self.check_folder(nearest)
        self.check_names(destination, nearest)
        self._check_leaves(source, nearest)

    def _check_leaves(self, source: Path, nearest: Path) -> None:
        """Raise OSError when source can not leave its folder whole."""
        self.check_folder(source.parent)
        if source.is_symlink() or not source.is_dir():
            return
        self.check_folder(source)
        if source.stat().st_dev == nearest.stat().st_dev:
            return
        for folder, _folders, files in os.walk(source):  # another disk: copied, then removed file by file
            self.check_folder(Path(folder))
            if locked := next((name for name in files if not os.access(Path(folder, name), os.R_OK)), None):
                raise PermissionError(f"{Path(folder, locked)} can not be read")
