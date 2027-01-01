"""The links on the way to a path."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path


class LinkSteps:
    """Follow a path as the system does, one link at a time: who made each link matters, not only where it ends."""

    MAX_LINKS = 40  # on one path, as the system does: more is a loop

    @classmethod
    def of(cls, path: Path) -> Iterator[Path]:
        """Each link that opening path goes through, where it really is, then the place where path ends."""
        here, left = Path(path.absolute().anchor), [*reversed(path.absolute().parts[1:])]
        followed = 0
        while left:
            part = left.pop()
            here = here.parent if part == ".." else here / part
            if followed < cls.MAX_LINKS and here.is_symlink():
                yield here
                followed += 1
                target = here.readlink()
                here = Path(target.anchor) if target.is_absolute() else here.parent
                left += reversed(target.parts[1:] if target.is_absolute() else target.parts)
        yield here
