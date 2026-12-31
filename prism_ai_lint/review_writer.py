"""Text changes of the interactive review (-i)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from prism_ai_lint.fix_applier import FixApplier
from prism_ai_lint.review_change import ReviewChange


class ReviewWriter(ReviewChange):
    """Write the (old, new) texts of one action. The new files come first: a text leaves a file only once the
    file that takes it over is on disk."""

    def check(self, edits: Mapping[Path, tuple[str, str]]) -> None:
        """Raise OSError when one of the texts can not be written."""
        self.ensure(*edits)
        for path, (old, new) in edits.items():
            if why := FixApplier.changed_since(path, old):
                raise OSError(f"{path}: {why}; review it again")
            self._encoded(path, new)
            if not path.exists():
                self.check_folder(self.nearest_folder(path))
                if path.is_symlink():  # its target is what the write makes
                    self.check_folder(path.resolve().parent)
            elif not os.access(path, os.W_OK):
                raise PermissionError(f"{path} is read-only")

    def write(self, edits: Mapping[Path, tuple[str, str]]) -> None:
        """Check, back up, then write."""
        self.check(edits)
        present = [path for path in edits if path.exists()]
        saved = FixApplier.backup(present)
        for path in sorted(edits, key=present.__contains__):
            place = path.resolve()
            data = self._encoded(path, edits[path][1])
            if path in present:
                self.restore.give_back(saved / place.relative_to(place.anchor), place)
            else:
                self.restore.remove_new(place, self.missing_folders(place))
                place.parent.mkdir(parents=True, exist_ok=True)
            with place.open("wb" if path in present else "xb") as file:  # x: never over what appeared meanwhile
                file.write(data)

    @staticmethod
    def _encoded(path: Path, text: str) -> bytes:
        """The bytes of text, with the line ends that the file has. Opening the file empties it, so this comes
        first: a text can hold a file name, and a file name that is not UTF-8 can not be written."""
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError as error:
            raise OSError(f"{path}: the new text can not be written as UTF-8 ({error.reason})") from error
        current = path.read_bytes() if path.is_file() else b""
        crlf = current.count(b"\r\n")
        return data.replace(b"\n", b"\r\n") if crlf and crlf == current.count(b"\n") else data
