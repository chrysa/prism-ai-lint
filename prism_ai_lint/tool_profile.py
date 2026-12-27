"""What prism-ai-lint does for one agent tool: the files it reads and the modes that apply."""

from __future__ import annotations

from dataclasses import asdict, dataclass

AUDIT_LEVELS = ("full", "report-only", "render-only")
FIX_LEVELS = ("tighten", "align-only", "none")


@dataclass(frozen=True)
class ToolProfile:
    """One row of the tool registry.

    audit: "full" (settings, permissions, hooks, MCP, skills...), "report-only" (named, never edited)
    or "render-only" (its instruction file is linted as an always-loaded render of AGENTS.md).
    fix: "tighten" (--fix repairs, never loosening), "align-only" (written only by --align --fix
    mirroring of deny/ask rules and the guard hook) or "none".
    align: part of the --align parity check. guard: the --guard hook judges edits to its config.
    convert: the --convert-to/--convert-from adapter serving it, or "".
    codes: finding-code prefixes its checks emit (each must exist in the hint table)."""

    tool: str
    config: tuple[str, ...]
    audit: str
    fix: str
    align: bool
    guard: bool
    convert: str
    codes: tuple[str, ...]

    def as_dict(self) -> dict:
        data = asdict(self)
        data["config"] = list(self.config)
        data["codes"] = list(self.codes)
        return data
