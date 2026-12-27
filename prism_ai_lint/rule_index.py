"""Find the first rule of a list that covers a given one, without comparing every pair."""

from __future__ import annotations

from collections import defaultdict

from prism_ai_lint.permission_rule import SHELL_TOOLS, PermissionRule


class RuleIndex:
    """Rules in list order. The index only proposes candidates; `PermissionRule.covers` decides, so the answer is
    the one a full comparison gives. A rule can be taken out, as the optimizer drops it."""

    def __init__(self, rules: list[str]) -> None:
        self._rules = rules
        self._live = [True] * len(rules)
        self._at: dict[str, list[int]] = defaultdict(list)  # text -> positions
        self._by_tool: dict[str, list[int]] = defaultdict(list)  # rules that may cover the whole tool
        self._by_prefix: dict[tuple[str, str], list[int]] = defaultdict(list)  # (tool or "mcp", covered prefix)
        self._lengths: dict[str, set[int]] = defaultdict(set)  # prefix lengths in use, per tool
        for i, rule in enumerate(rules):
            self._at[rule].append(i)
            self._add(i, rule)

    def _add(self, i: int, rule: str) -> None:
        parsed = PermissionRule.split(rule)
        if not parsed:
            return
        tool, spec = parsed
        if spec is None or spec.strip() in ("*", ":*"):
            self._by_tool[tool].append(i)
        if spec is None and tool.startswith("mcp__"):
            self._add_prefix("mcp", tool[:-1] if tool.endswith("*") else tool + "__", i)
        elif spec is not None and tool in SHELL_TOOLS:
            prefix, kind = PermissionRule.trailing_wildcard(spec)
            if kind is not None:
                self._add_prefix(tool, prefix, i)

    def _add_prefix(self, group: str, prefix: str, i: int) -> None:
        self._by_prefix[group, prefix].append(i)
        self._lengths[group].add(len(prefix))

    def _prefixed(self, group: str, text: str) -> list[int]:
        found: list[int] = []
        for size in self._lengths.get(group, ()):
            if size <= len(text):
                found += self._by_prefix.get((group, text[:size]), ())
        return found

    def first_cover(self, rule: str, or_equal: bool = False) -> str | None:
        """The first rule still in the list that covers this one (or, with or_equal, is the same text)."""
        candidates = list(self._at.get(rule, ())) if or_equal else []
        if parsed := PermissionRule.split(rule):
            tool, spec = parsed
            candidates += self._by_tool.get(tool, ())
            if tool.startswith("mcp__"):
                candidates += self._prefixed("mcp", tool)
            if spec is not None and tool in SHELL_TOOLS:
                candidates += self._prefixed(tool, PermissionRule.trailing_wildcard(spec)[0])
        for i in sorted(candidates):
            known = self._rules[i]
            if self._live[i] and ((or_equal and known == rule) or PermissionRule.covers(known, rule)):
                return known
        return None

    def discard(self, rule: str) -> None:
        """Take the first occurrence of this text out."""
        self._live[self._at[rule].pop(0)] = False
