"""Text changes of the interactive review (-i)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from prism_ai_lint.fix_applier import FixApplier
from prism_ai_lint.review_change import ReviewChange
from prism_ai_lint.whole_file import WholeFile


class ReviewWriter(ReviewChange):
    """Write the (old, new) texts of one action. The new files come first: a text leaves a file only once the
    file that takes it over is on disk."""

    def check(self, edits: Mapping[Path, tuple[str, str]]) -> None:
        """Raise OSError when one of the texts can not be written."""
        self.ensure(*edits)
        for path, (old, new) in edits.items():
            if why := FixApplier.changed_since(path, old):
                raise OSError(f"{path}: {why}; review it again")
            WholeFile.encoded(path, new)
            if not path.exists():
                nearest = self.nearest_folder(path)
                self.check_folder(nearest)
                self.check_names(path, nearest)
                if path.is_symlink():  # its target is what the write makes
                    self.check_folder(path.resolve().parent)
            elif not os.access(path, os.W_OK):
                raise PermissionError(f"{path} is read-only")

    def write(self, edits: Mapping[Path, tuple[str, str]]) -> None:
        """Check, back up, then write."""
        self.check(edits)
        present = [path for path in edits if path.exists()]
        saved = FixApplier.backup(present)
        new_files: list[Path] = []
        for path in sorted(edits, key=present.__contains__):
            place = path.resolve()
            data = WholeFile.encoded(path, edits[path][1])
            if path in present:
                self.restore.give_back(saved / place.relative_to(place.anchor), place, new_files)
                WholeFile.rewrite(place, data)
            else:
                self.restore.remove_new(place, self.missing_folders(place))
                place.parent.mkdir(parents=True, exist_ok=True)
                WholeFile.create(place, data)
                new_files.append(place)
