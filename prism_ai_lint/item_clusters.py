"""Group the positions of a list that belong together, and keep why."""

from __future__ import annotations


class ItemClusters:
    """Union-find over positions. Each cluster keeps the strongest reason it was joined for."""

    RANK = ("DUP_EXACT", "DUP_NAME", "DUP_SIMILAR")  # strongest first

    def __init__(self, size: int, focus: set[int] | None = None) -> None:
        self._parent = list(range(size))
        self._reason: dict[int, str] = {}
        self._focus = focus

    def _root(self, i: int) -> int:
        while self._parent[i] != i:
            self._parent[i] = self._parent[self._parent[i]]
            i = self._parent[i]
        return i

    def in_focus(self, i: int, j: int) -> bool:
        """With a focus, only pairs that touch it count."""
        return self._focus is None or i in self._focus or j in self._focus

    def join(self, i: int, j: int, why: str) -> None:
        if not self.in_focus(i, j):
            return
        root = self._root(i)
        self._parent[self._root(j)] = root
        known = self._reason.get(root)
        if known is None or self.RANK.index(why) < self.RANK.index(known):
            self._reason[root] = why

    def groups(self) -> list[tuple[str, list[int]]]:
        """(reason, positions) of each cluster of two or more."""
        members: dict[int, list[int]] = {}
        for i in range(len(self._parent)):
            members.setdefault(self._root(i), []).append(i)
        return [(self._reason[root], found) for root, found in members.items() if len(found) > 1]
