"""What the writer and the mover of the interactive review (-i) share."""

from __future__ import annotations

import os
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from prism_ai_lint.restore_log import RestoreLog


class ReviewChange:
    """One action of the review. All its checks come before its first change, so a refused action changes nothing;
    each change comes after its undo, so an action that stops half way can be undone (D-058)."""

    def __init__(self, ensure: Callable[..., None], restore: RestoreLog) -> None:
        self.ensure = ensure
        self.restore = restore

    @staticmethod
    def place(path: Path) -> Path:
        """Where path really is. Its last part is not followed: a link is an item of its own."""
        return path.parent.resolve() / path.name

    @staticmethod
    def missing_folders(place: Path) -> list[Path]:
        """The folders to make for a real place, the deepest first."""
        return [folder for folder in place.parents if not os.path.lexists(folder)]

    @staticmethod
    def nearest_folder(path: Path) -> Path:
        """What exists already on the way to path: a folder, or something that stands in the way of one."""
        return next(folder for folder in path.absolute().parents if os.path.lexists(folder))

    @staticmethod
    def check_names(path: Path, nearest: Path) -> None:
        """Raise OSError when a name on the way from the folder nearest to path is not possible there, too long for
        instance: os.path.lexists only says that there is no such file."""
        for name in path.absolute().relative_to(nearest).parts:
            with suppress(FileNotFoundError):
                (nearest / name).lstat()

    @staticmethod
    def check_folder(folder: Path) -> None:
        """Raise OSError unless entries can be made in folder, and taken out of it."""
        if not folder.is_dir():
            raise NotADirectoryError(f"{folder} is not a folder")
        if not os.access(folder, os.W_OK | os.X_OK):
            raise PermissionError(f"{folder} is read-only")
