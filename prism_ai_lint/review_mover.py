"""Moves of the interactive review (-i): all checks first, then each move with its undo (SEC-01, D-058)."""

from __future__ import annotations

import os
import shlex
import shutil
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from prism_ai_lint._markup import slugify


class ReviewMover:
    """Move the items of one action. A refusal comes before the first move, so it leaves them all in place."""

    def __init__(self, ensure: Callable[..., None], restore: list[str]) -> None:
        self.ensure = ensure
        self.restore = restore

    @staticmethod
    def places(sources: Iterable[Path], folder: Path) -> dict[Path, Path]:
        """A free place in folder for each source: its own name, else its parent's name in front."""
        moves: dict[Path, Path] = {}
        for source in sources:
            names = (source.name, f"{slugify(source.parent.name)}-{source.name}")
            free = [folder / n for n in names if folder / n not in moves.values() and not os.path.lexists(folder / n)]
            if not free:
                raise FileExistsError(f"{folder / source.name} already exists")
            moves[source] = free[0]
        return moves

    def move(self, moves: Mapping[Path, Path]) -> None:
        """Move each source to its destination."""
        for source, destination in moves.items():
            if not os.path.lexists(source):  # an earlier action of the review may have taken it
                raise FileNotFoundError(f"{source} is no longer there; run the review again")
            # A move changes the folder that holds the item; what a link points to is not touched.
            self.ensure(source.parent, destination)
            self._check_free(destination)
        for source, destination in moves.items():
            self._move(source, destination)

    def trash(self, item: Path, trash_root: Path) -> None:
        """Take an item out of the scanned folders, into the session trash."""
        self.ensure(item.parent)
        place = item.parent.resolve() / item.name  # where a link is, not where it points
        self._move(item, trash_root / place.relative_to(place.anchor))

    @staticmethod
    def _check_free(destination: Path) -> None:
        if os.path.lexists(destination):  # shutil.move would replace a file, or move into a folder
            raise FileExistsError(f"{destination} already exists")

    def _move(self, source: Path, destination: Path) -> None:
        self._check_free(destination)
        created = [folder for folder in destination.parents if not folder.exists()]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, destination)
        undo = f"mkdir -p {self._quoted(source.parent)} && mv {self._quoted(destination, source)}"
        if created:  # rmdir keeps a folder that holds something
            undo += f" && {{ rmdir {self._quoted(*created)} 2>/dev/null || :; }}"
        self.restore.append(undo)

    @staticmethod
    def _quoted(*paths: Path) -> str:
        """Shell words: a file name of a scanned project must never become a command."""
        return " ".join(shlex.quote(str(path.absolute())) for path in paths)
