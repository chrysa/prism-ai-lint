"""Repair and tighten the `permissions` block of one settings file."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

from prism_ai_lint._reference import PERMISSION_MODES, READONLY_BUILTINS
from prism_ai_lint._runtime import dedupe, log
from prism_ai_lint.permission_rule import RTK_PREFIX, PermissionRule
from prism_ai_lint.report import Report
from prism_ai_lint.rule_index import RuleIndex
from prism_ai_lint.rule_repairer import RuleRepairer

KEYS = ("allow", "ask", "deny")
RTK_RUNNERS = ("proxy", "test", "err", "summary")  # rtk wrappers that run any command
SHADOWED_SHOWN = 5
TWINS_SHOWN = 4


class PermissionOptimizer:
    """One settings file, one pass. Allow rules are dropped, moved to ask or routed through rtk, never made to work; deny and ask
    rules only lose exact duplicates and rules a broader one of the same list covers (never loosen)."""

    def __init__(
        self,
        policy: dict,
        path: Path,
        rep: Report,
        scope: str,
        rtk_rewrites: Callable[[str], bool],
        rtk_never_rewrites: Callable[[str], bool],
    ) -> None:
        self.pol = policy["permissions"]
        self.path = path
        self.rep = rep
        self.scope = scope
        self.rtk_rewrites = rtk_rewrites
        self.rtk_never_rewrites = rtk_never_rewrites
        self.lists: dict[str, list[str]] = {}

    def optimize(self, perms: dict, sandbox_on: bool) -> dict:
        out: dict = copy.deepcopy(perms)
        raw = {k: self._rules_of(k, out.get(k)) for k in KEYS}
        counts = ", ".join(f"{len(v)} {k}" for k, v in raw.items())
        log(1, f"permissions: {counts}, mode={out.get('defaultMode', 'default')}", 1)
        for key, rules in raw.items():
            self.lists[key] = self._repaired(key, rules)
        self._check_mode(out)
        self._drop_forbidden()
        self._report_broad_commands()
        self._ask_for_external_actions()
        if self.pol["require_rtk"]:
            self._route_through_rtk()
        else:
            self._drop_readonly()
        self._drop_denied()
        self._drop_shadowed()
        if self.scope == "project" and self.path.name == "settings.json":
            self._add_required_deny()
        if self.pol["require_rtk"] and self.pol.get("rtk_twin_deny", True):
            self._add_rtk_twins()
        if not sandbox_on and any(PermissionRule.command_of(d) in ("curl", "wget") for d in self.lists["deny"]):
            msg = "deny rules on curl/wget are not a network boundary; enable sandbox.network.allowedDomains"
            self._add("info", "PERM_NET_DENY", msg)
        for key, rules in self.lists.items():
            if rules:
                out[key] = rules
            elif not out.get(key) or isinstance(out[key], list):
                out.pop(key, None)
        return out

    def _add(self, level: str, code: str, msg: str, fixable: bool = False) -> None:
        self.rep.add(level, code, self.path, msg, fixable)

    def _rules_of(self, key: str, value: Any) -> list:
        """The rules under key. For deny and ask, a lone string is one rule and the keys of an object are rules;
        for allow both are left alone: a list would grant what Claude Code ignores today (never loosen)."""
        if not value or isinstance(value, list):
            return list(value or [])
        rules: list = []
        if key != "allow" and isinstance(value, str | dict):
            rules = [value] if isinstance(value, str) else list(value)
        action = "rewritten as a list" if rules else "left as is, write a list"
        msg = f"{key}: must be a list of rules, not {type(value).__name__} ({action})"
        self._add("error", "PERM_SYNTAX", msg, bool(rules))
        return rules

    @staticmethod
    def _spec(rule: str) -> str:
        parsed = PermissionRule.split(rule)
        return (parsed[1] if parsed else None) or ""

    def _repaired(self, key: str, rules: list) -> list[str]:
        repairer = RuleRepairer(key, self.scope, self.path, self.rep, self.pol.get("rule_style", "keep"))
        repaired = [r for r in map(repairer.repair, rules) if r]
        unique = dedupe(repaired)
        if dup := len(repaired) - len(unique):
            self._add("warn", "PERM_DUPLICATE", f"{key}: {dup} duplicate rule(s)", True)
        return unique

    def _check_mode(self, out: dict) -> None:
        mode = out.get("defaultMode")
        if mode in ("bypassPermissions", "auto") and self.scope == "project":
            self._add("warn", "PERM_MODE_DEAD", f"defaultMode={mode} has no effect here (removed)", True)
            out.pop("defaultMode")
        elif mode and not (isinstance(mode, str) and mode in PERMISSION_MODES):
            self._add("warn", "PERM_MODE_UNKNOWN", f"defaultMode={mode!r} is not a documented permission mode")
        elif mode == "bypassPermissions":
            msg = 'defaultMode=bypassPermissions disables every prompt; consider "disableBypassPermissionsMode": "disable"'
            self._add("error", "PERM_BYPASS", msg)

    def _drop_forbidden(self) -> None:
        allow = self.lists["allow"]
        for r in [r for r in allow if r in self.pol["forbidden_allow"]]:
            self._add("error", "PERM_TOO_BROAD", f"allow: {r!r} grants unrestricted execution (dropped)", True)
            log(2, f"allow: drop {r}", 2)
            allow.remove(r)

    def _report_broad_commands(self) -> None:
        for r in self.lists["allow"]:
            cmd = PermissionRule.command_of(r)
            if cmd is None:
                continue
            spec = self._spec(r)
            via_rtk = spec.startswith(RTK_PREFIX)
            runners = [x for x in self.pol["exec_runners"] if not (via_rtk and x == "env")]
            if via_rtk:
                runners += RTK_RUNNERS
            if cmd in runners and PermissionRule.trailing_wildcard(spec)[1]:
                msg = f"allow: {r!r} allows any command run through {cmd!r}; list exact inner commands"
                self._add("warn", "PERM_EXEC_RUNNER", msg)
            tokens = cmd.split()
            if tokens and (tokens[0].startswith("*") or "*" in "".join(tokens[1:2])):
                self._add("warn", "PERM_WILDCARD_EARLY", f"allow: {r!r} has a wildcard before the subcommand")

    def _ask_for_external_actions(self) -> None:
        allow, ask = self.lists["allow"], self.lists["ask"]
        for r in list(allow):
            hit = PermissionRule.matches_prefix(r, self.pol["external_action_prefixes"])
            if not hit:
                continue
            self._add(
                "warn", "PERM_EXTERNAL_ACTION", f"allow: {r!r} is an external action ({hit}); moved to 'ask'", True
            )
            log(2, f"allow -> ask: {r}", 2)
            allow.remove(r)
            if r not in ask:
                ask.append(r)

    def _route_through_rtk(self) -> None:
        allow = self.lists["allow"]
        for r in allow:
            self._report_dead_rtk(r)
        wrapped = [self._wrap_supported(r) for r in allow]
        changed = [(a, b) for a, b in zip(allow, wrapped, strict=True) if a != b]
        for a, b in changed:
            log(2, f"rtk: {a} -> {b}", 2)
        if changed:
            self._add("warn", "PERM_RTK", f"allow: {len(changed)} Bash rule(s) not routed through rtk", True)
        self.lists["allow"] = dedupe(wrapped)

    def _wrap_supported(self, r: str) -> str:
        cmd = PermissionRule.command_of(r)
        return PermissionRule.rtk_wrap(r, self.pol["rtk_exempt"]) if cmd is None or self.rtk_rewrites(cmd) else r

    def _report_dead_rtk(self, r: str) -> None:
        """`Bash(rtk x)` never matches when rtk does not rewrite x; `Bash(x)` would be a new grant (D-057)."""
        spec = self._spec(r)
        if not r.startswith("Bash(") or not spec.startswith(RTK_PREFIX):
            return
        inner = PermissionRule.trailing_wildcard(spec.removeprefix(RTK_PREFIX))[0]
        first = next(iter(inner.split()), None)
        if first is None or first in self.pol["rtk_exempt"] or not self.rtk_never_rewrites(inner):
            return
        plain = f"Bash({spec.removeprefix(RTK_PREFIX)})"
        msg = f"allow: {r!r} never matches (rtk does not rewrite {first!r}); {plain!r} would grant it (not changed)"
        self._add("warn", "RTK_DEAD_RULE", msg)

    def _drop_readonly(self) -> None:
        redundant = [
            r
            for r in self.lists["allow"]
            if (c := PermissionRule.command_of(r))
            and not READONLY_BUILTINS.isdisjoint(c.split()[:1])
            and not self._spec(r).startswith(RTK_PREFIX)
        ]
        if redundant:
            msg = "allow: built-in read-only commands need no rule: " + ", ".join(redundant[:SHADOWED_SHOWN])
            self._add("info", "PERM_READONLY", msg, True)
            self.lists["allow"] = [r for r in self.lists["allow"] if r not in redundant]

    def _drop_denied(self) -> None:
        allow, ask, deny = (self.lists[k] for k in KEYS)
        denied, asked, kept = RuleIndex(deny), RuleIndex(ask), []
        for r in allow:
            if by := denied.first_cover(r, or_equal=True):
                msg = f"allow: {r!r} can never apply (denied by {by!r}; removed)"
                self._add("warn", "PERM_DEAD_ALLOW", msg, True)
                continue
            kept.append(r)
            if by := asked.first_cover(r):
                self._add("info", "PERM_ASK_SHADOW", f"allow: {r!r} still prompts because of ask {by!r}")
        allow[:] = kept

    @staticmethod
    def _some(items: list[str], shown: int) -> str:
        return ", ".join(items[:shown]) + (" ..." if len(items) > shown else "")

    @staticmethod
    def _covered(rules: list[str]) -> dict[str, str]:
        """{rule: the kept rule that covers it}. Two equivalent rules cover each other ("Bash(rm *)" and
        "Bash(rm:*)"): only a rule that stays may justify dropping another, and the first one stays."""
        kept, by = RuleIndex(rules), {}
        for b in reversed(rules):
            if b.split("(", 1)[-1].startswith("!"):
                continue
            if cover := kept.first_cover(b):
                by[b] = cover
                kept.discard(b)
        return by

    def _drop_shadowed(self) -> None:
        for key, rules in self.lists.items():
            by = self._covered(rules)
            shadowed = [b for b in rules if b in by]
            if not shadowed:
                continue
            msg = f"{key}: {len(shadowed)} rule(s) covered by broader ones: {self._some(shadowed, SHADOWED_SHOWN)}"
            self._add("info", "PERM_SHADOWED", msg, True)
            for b in shadowed:
                log(2, f"{key}: drop {b} (covered by {by[b]})", 2)
            rules[:] = [r for r in rules if r not in by]

    def _add_required_deny(self) -> None:
        deny = self.lists["deny"]
        missing = [d for d in self.pol["required_deny"] if d not in deny]
        if not missing:
            return
        self._add("warn", "PERM_MISSING_DENY", "deny: sensitive paths not protected: " + ", ".join(missing), True)
        # Negated rules ("Read(!.env.example)") only make sense after the rules they carve out of.
        first_negated = next((i for i, d in enumerate(deny) if "(!" in d), len(deny))
        deny[first_negated:first_negated] = [d for d in missing if "(!" not in d]
        deny.extend(d for d in missing if "(!" in d)

    def _add_rtk_twins(self) -> None:
        for key in ("deny", "ask"):
            rules = self.lists[key]
            known = set(rules)
            twins = [t for r in rules if (t := PermissionRule.rtk_twin(r, self.pol["rtk_exempt"])) and t not in known]
            if twins:
                self._add(
                    "warn", "PERM_RTK_TWIN", f"{key}: add rtk/non-rtk twins: {self._some(twins, TWINS_SHOWN)}", True
                )
                rules.extend(dedupe(twins))
