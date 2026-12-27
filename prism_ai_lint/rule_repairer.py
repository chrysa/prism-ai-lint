"""Normalize one permission rule so that Claude Code reads it as intended."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlparse

from prism_ai_lint._reference import (
    ABS_ROOTS,
    KNOWN_TOOLS,
    LEGACY_TOOLS,
    PATH_TOOL_REMAP,
    PRIMARY_PARAMS,
    RULE_ONLY_TOOLS,
    SPECIFIER_TOOLS,
)
from prism_ai_lint._runtime import log
from prism_ai_lint.permission_rule import SHELL_TOOLS, PermissionRule
from prism_ai_lint.report import Report

ALIASED_TOOLS = frozenset({"Task"})  # old names Claude Code still honours: renaming them changes no grant


class RuleRepairer:
    """Repair the rules of one list (`allow`, `ask` or `deny`) of one settings file; every repair is reported.

    An `allow` rule that Claude Code ignores grants nothing: its working form is reported, never written (D-057)."""

    LOOSE_RE = re.compile(r"^([A-Za-z_*][\w*-]*)\s*(?:\((.*?)(\))?|:\s*(.+)|\s+(.+))?$", re.S)
    COLON_MID_RE = re.compile(r":\*(?=\s*\S)")
    COLON_MID_SUB_RE = re.compile(r"(?<!\s)\s*:\*(?=\s*\S)")  # the lookbehind keeps long blank runs linear
    TOOL_CASE: ClassVar[dict[str, str]] = {t.lower(): t for t in KNOWN_TOOLS | RULE_ONLY_TOOLS | set(LEGACY_TOOLS)}

    def __init__(self, key: str, scope: str, path: Path, rep: Report, rule_style: str = "keep") -> None:
        self.key = key
        self.scope = scope
        self.path = path
        self.rep = rep
        self.rule_style = rule_style
        self._would_grant = False  # the current allow rule has a working form that grants more than it does today

    def repair(self, rule: Any) -> str | None:
        """The repaired rule, or None to drop it. An allow rule left for the human comes back as written."""
        self._would_grant = False
        fixed = self._repaired(rule)
        return rule if fixed is not None and self._would_grant else fixed

    def _repaired(self, rule: Any) -> str | None:
        r = self._strict_syntax(rule)
        if r is None:
            return None
        r = self._current_tool(r)
        tool, spec = self._parts(r)
        if tool.startswith("mcp__") and spec is not None:
            self._note("error", "PERM_MCP_PARENS", f"{r!r} is skipped by Claude Code (dropped)")
            return None
        for step in (
            self._primary_param,
            self._path_tool,
            self._web_fetch_domain,
            self._no_specifier,
            self._literal_colon,
            self._path_anchor,
        ):
            r = step(r)
        return self._wildcard_style(r) if self._tool_is_loaded(r) else None

    def _note(self, level: str, code: str, msg: str, fixable: bool = True) -> None:
        self.rep.add(level, code, self.path, f"{self.key}: {msg}", fixable)
        log(2, f"{self.key}: {msg}", 2)

    def _rewrite(self, level: str, code: str, problem: str, new: str) -> str:
        """Report a rewrite that makes an ignored rule work; for an allow rule that is a new grant (never loosen)."""
        if self.key == "allow":
            self._would_grant = True
            self._note(level, code, f"{problem}; {new!r} would grant it (not changed, decide by hand)", False)
        else:
            self._note(level, code, f"{problem}; rewritten as {new!r}")
        return new

    def _widens(self, code: str, r: str, tool: str) -> None:
        """Without its specifier an allow rule grants the whole tool: left for the human (never loosen)."""
        self._note(
            "warn", code, f"{r!r} is not a valid rule; {tool!r} alone would allow every use (not changed)", False
        )

    @staticmethod
    def _parts(rule: str) -> tuple[str, str | None]:
        return PermissionRule.split(rule) or (rule, None)

    @staticmethod
    def _host(url: str) -> str | None:
        """Host of a URL or bare domain; None when there is none or the URL is malformed ("http://[x")."""
        try:
            return urlparse(url if "://" in url else "https://" + url).hostname
        except ValueError:
            return None

    def _strict_syntax(self, rule: Any) -> str | None:
        """Accept "Tool: spec", "Tool spec", "tool(...)" and a missing closing parenthesis."""
        if not isinstance(rule, str) or not rule.strip():
            self._note("error", "PERM_SYNTAX", f"non-string or empty rule {rule!r} (dropped)")
            return None
        r = rule.strip()
        m = self.LOOSE_RE.match(r)
        if not m:
            self._note("error", "PERM_SYNTAX", f"invalid rule {r!r} (dropped)")
            return None
        tool, spec_p, closed, spec_colon, spec_space = m.groups()
        if spec_p is not None and closed is None and not spec_p.strip():
            self._note("error", "PERM_SYNTAX", f"{r!r} has an unbalanced parenthesis; intent unknown (dropped)")
            return None
        spec = spec_p if spec_p is not None else (spec_colon or spec_space)
        if not tool.startswith("mcp__") and "*" not in tool:
            tool = self.TOOL_CASE.get(tool.lower(), tool)
        fixed = tool if spec is None else f"{tool}({spec.strip()})"
        if fixed != r:
            return self._rewrite("warn", "PERM_SYNTAX", f"{r!r} is not valid rule syntax", fixed)
        return fixed

    def _current_tool(self, r: str) -> str:
        tool, spec = self._parts(r)
        if tool not in LEGACY_TOOLS or (tool == "MultiEdit" and spec):
            return r
        new = LEGACY_TOOLS[tool] if spec is None else f"{LEGACY_TOOLS[tool]}({spec})"
        problem = f"{r!r} uses legacy tool {tool!r}"
        if tool in ALIASED_TOOLS:
            self._note("warn", "PERM_LEGACY_TOOL", f"{problem}; rewritten as {new!r}")
            return new
        return self._rewrite("warn", "PERM_LEGACY_TOOL", problem, new)

    def _primary_param(self, r: str) -> str:
        """A parameter rule on the tool's primary field is ignored: use the plain specifier."""
        tool, spec = self._parts(r)
        pm = re.match(r"^\s*(\w+)\s*:(.*)$", spec) if spec is not None else None
        if pm is None or pm.group(1) not in PRIMARY_PARAMS:
            return r
        value = pm.group(2).strip()
        if not value and self.key == "allow":
            self._widens("PERM_PRIMARY_PARAM", r, tool)
            return r
        if tool == "WebFetch":
            new = f"WebFetch(domain:{self._host(value) or value})"
        else:
            new = f"{tool}({value})" if value else tool
        return self._rewrite("error", "PERM_PRIMARY_PARAM", f"{r!r} is ignored by Claude Code", new)

    def _path_tool(self, r: str) -> str:
        """Path rules of some tools are never consulted: the Read or Edit rule is."""
        tool, spec = self._parts(r)
        if tool not in PATH_TOOL_REMAP or not spec:
            return r
        new = f"{PATH_TOOL_REMAP[tool]}({spec})"
        return self._rewrite("warn", "PERM_PATH_TOOL", f"{r!r} is never consulted", new)

    def _web_fetch_domain(self, r: str) -> str:
        tool, spec = self._parts(r)
        if tool != "WebFetch" or not spec or spec.startswith("domain:") or re.match(r"^\s*\w+\s*:(?!//)", spec):
            return r
        host = self._host(spec)
        if not host:
            return r
        new = f"WebFetch(domain:{host})"
        return self._rewrite("warn", "PERM_WEBFETCH", f"{r!r} is not a domain rule", new)

    def _no_specifier(self, r: str) -> str:
        tool, spec = self._parts(r)
        if spec is None or tool not in KNOWN_TOOLS or tool in SPECIFIER_TOOLS:
            return r
        if self.key in ("deny", "ask") and re.match(r"^\s*\w+\s*:", spec):
            return r
        if self.key == "allow":
            self._widens("PERM_NO_SPECIFIER", r, tool)
            return r
        self._note("warn", "PERM_NO_SPECIFIER", f"{r!r}: {tool} takes no specifier; rewritten as {tool!r}")
        return tool

    def _literal_colon(self, r: str) -> str:
        """':*' in the middle of a command is a literal colon."""
        tool, spec = self._parts(r)
        if tool not in SHELL_TOOLS or not spec or not self.COLON_MID_RE.search(spec):
            return r
        new = f"{tool}({self.COLON_MID_SUB_RE.sub(' *', spec)})"
        return self._rewrite("error", "PERM_COLON_MID", f"{r!r} never matches", new)

    def _path_anchor(self, r: str) -> str:
        tool, spec = self._parts(r)
        if tool not in ("Read", "Edit") or not spec or not spec.startswith("/") or spec.startswith("//"):
            return r
        if spec.lstrip("/").split("/", 1)[0] in ABS_ROOTS:
            new = f"{tool}(/{spec})"
            return self._rewrite("warn", "PERM_ABS_PATH", f"{r!r} anchors at the settings source", new)
        if self.scope == "user":
            self._note("info", "PERM_USER_ANCHOR", f"{r!r} resolves under ~/.claude/ in user settings", False)
        return r

    def _tool_is_loaded(self, r: str) -> bool:
        """False when Claude Code skips the rule: an allow rule with an unanchored tool glob."""
        tool, _ = self._parts(r)
        if "*" in tool:
            if self.key == "allow" and not re.match(r"^mcp__[^*_][^*]*?__", tool):
                self._note("warn", "PERM_UNANCHORED_GLOB", f"{r!r} is skipped for allow rules (dropped)")
                return False
        elif not tool.startswith("mcp__") and tool not in KNOWN_TOOLS | RULE_ONLY_TOOLS:
            self._note("warn", "PERM_UNKNOWN_TOOL", f"unknown tool {tool!r} in {r!r}", False)
        return True

    def _wildcard_style(self, r: str) -> str:
        tool, spec = self._parts(r)
        if tool not in SHELL_TOOLS or not spec or self.rule_style not in ("space", "colon"):
            return r
        prefix, kind = PermissionRule.trailing_wildcard(spec)
        if kind not in ("space", "colon") or kind == self.rule_style:
            return r
        new = f"{tool}({prefix}{' *' if self.rule_style == 'space' else ':*'})"
        self._note("info", "PERM_STYLE", f"{r!r} -> {new!r} (rule_style={self.rule_style})")
        return new
