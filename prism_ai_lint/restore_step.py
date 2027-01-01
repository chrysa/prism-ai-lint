"""One step of the undo of a session."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class RestoreStep:
    """A command of the undo script, the places it changes, and the later steps that it waits for."""

    command: str
    places: tuple[str, ...]
    later: tuple[int, ...] = ()

    def line(self, number: int) -> str:
        return " ".join(["undo", *map(str, (number, *self.later)), "--", self.command])

    def before(self, number: int, places: Iterable[str]) -> RestoreStep:
        """This step, now that the step number has changed places. It waits for that one when they have a place in
        common, or when one place is inside the other."""
        if any(self._meet(mine, other) for mine in self.places for other in places):
            return replace(self, later=(*self.later, number))
        return self

    @staticmethod
    def _meet(one: str, other: str) -> bool:
        return one == other or one.startswith(other + os.sep) or other.startswith(one + os.sep)
