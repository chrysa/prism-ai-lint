"""Parse and compare the permission rules of Claude Code settings (`Tool`, `Tool(specifier)`)."""

from __future__ import annotations

import re

SHELL_TOOLS = frozenset({"Bash", "PowerShell", "Monitor"})
RTK_PREFIX = "rtk "


class PermissionRule:
    """What a rule names, what it covers, and its rtk forms. Text in, text out: nothing is written."""

    RULE_RE = re.compile(r"^(?P<tool>[A-Za-z_*][\w*-]*)(?:\((?P<spec>.*)\))?$", re.S)
    MCP_SERVER_SEPARATORS = 2  # "mcp__server__*": a rule with more separators already names one tool

    @classmethod
    def split(cls, rule: str) -> tuple[str, str | None] | None:
        m = cls.RULE_RE.match(rule.strip()) if isinstance(rule, str) else None
        return (m.group("tool"), m.group("spec")) if m else None

    @staticmethod
    def trailing_wildcard(spec: str) -> tuple[str, str | None]:
        """(prefix, kind) where kind is 'space' (' *'), 'colon' (':*'), 'glued' ('x*') or None."""
        s = spec.strip()
        if s.endswith(":*"):
            return s[:-2].rstrip(), "colon"
        if s.endswith(" *"):
            return s[:-2].rstrip(), "space"
        if s.endswith("*") and "*" not in s[:-1]:
            return s[:-1], "glued"
        return s, None

    @classmethod
    def covers(cls, a: str, b: str) -> bool:
        """True if rule a matches everything rule b matches (a != b)."""
        pa, pb = cls.split(a), cls.split(b)
        if a == b or not pa or not pb:
            return False
        (ta, sa), (tb, sb) = pa, pb
        if ta.startswith("mcp__") and tb.startswith("mcp__") and sa is None and sb is None:
            base = ta[:-1] if ta.endswith("*") else ta + "__"
            return tb.startswith(base) and ta.count("__") <= cls.MCP_SERVER_SEPARATORS
        if ta != tb:
            return False
        if sa is None or sa.strip() in ("*", ":*"):
            return True
        return sb is not None and ta in SHELL_TOOLS and cls._covers_command(sa, sb)

    @classmethod
    def _covers_command(cls, sa: str, sb: str) -> bool:
        prefix_a, kind_a = cls.trailing_wildcard(sa)
        if kind_a is None or "*" in prefix_a:
            return False
        prefix_b, kind_b = cls.trailing_wildcard(sb)
        if kind_a == "glued":
            return prefix_b.startswith(prefix_a)
        # "rm*" also matches "rmdir", which "rm *" does not.
        return (prefix_b == prefix_a and kind_b != "glued") or prefix_b.startswith(prefix_a + " ")

    @classmethod
    def command_of(cls, rule: str) -> str | None:
        """Command prefix of a Bash/PowerShell rule, without rtk and trailing wildcard."""
        parsed = cls.split(rule)
        if not parsed or parsed[0] not in SHELL_TOOLS or not parsed[1]:
            return None
        return cls.trailing_wildcard(parsed[1])[0].removeprefix(RTK_PREFIX)

    @classmethod
    def matches_prefix(cls, rule: str, prefixes: list[str]) -> str | None:
        cmd = cls.command_of(rule)
        if cmd is None:
            return None
        return next((p for p in prefixes if cmd == p or cmd.startswith((p + " ", p + ":"))), None)

    @classmethod
    def _bash_command(cls, rule: str) -> tuple[str, str] | None:
        """(specifier, first word) of a Bash rule that has a specifier, else None."""
        parsed = cls.split(rule)
        if not parsed or parsed[0] != "Bash" or not parsed[1]:
            return None
        spec = parsed[1].strip()
        return spec, re.split(r"[\s:]", spec, maxsplit=1)[0]

    @classmethod
    def rtk_wrap(cls, rule: str, exempt: list[str]) -> str:
        parsed = cls._bash_command(rule)
        if parsed is None:
            return rule
        spec, first = parsed
        if not first or first in exempt or first.startswith("*") or spec.startswith(RTK_PREFIX):
            return rule
        return f"Bash({RTK_PREFIX}{spec})"

    @classmethod
    def rtk_twin(cls, rule: str, exempt: list[str]) -> str | None:
        parsed = cls._bash_command(rule)
        if parsed is None:
            return None
        spec, first = parsed
        if spec.startswith(RTK_PREFIX):
            return f"Bash({spec.removeprefix(RTK_PREFIX)})"
        # A path is not a command (e.g. "Bash(~/.ssh/**)", a Read rule written as Bash): rtk cannot prefix it.
        if not first or first in exempt or first.startswith(("*", "~", ".")) or "/" in first:
            return None
        return f"Bash({RTK_PREFIX}{spec})"
