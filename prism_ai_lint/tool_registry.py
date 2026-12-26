"""The registry of agent tools prism-ai-lint knows, and what each mode does for them (--list-tools).

The rows state today's behaviour, not a roadmap: tests/test_tool_registry.py checks every code
prefix against the hint table, every adapter against the conversion adapters, and the table in
docs/tool-registry.md against this data."""

from __future__ import annotations

from prism_ai_lint.tool_profile import ToolProfile

REGISTRY_SCHEMA_VERSION = 1

PROFILES: tuple[ToolProfile, ...] = (
    ToolProfile(
        tool="claude-code",
        config=(
            "CLAUDE.md",
            ".claude/settings.json",
            ".claude/settings.local.json",
            ".claude/rules/",
            ".claude/skills/",
            ".claude/agents/",
            ".claude/commands/",
            ".mcp.json",
            "<config dir>/",
        ),
        audit="full",
        fix="tighten",
        align=True,
        guard=True,
        convert="claude",
        codes=("PERM", "HOOK", "SETTINGS", "MCP", "SKILL", "AGENT", "INSTR", "ATTR", "PLUGIN", "TOKEN"),
    ),
    ToolProfile(
        tool="codex",
        config=(
            "AGENTS.md",
            "AGENTS.override.md",
            ".codex/config.toml",
            ".codex/rules/",
            ".codex/hooks.json",
            "~/.codex/",
        ),
        audit="full",
        fix="align-only",
        align=True,
        guard=True,
        convert="codex",
        codes=("CODEX", "ALIGN"),
    ),
    ToolProfile(
        tool="agents-md",
        config=("AGENTS.md",),
        audit="full",
        fix="none",
        align=False,
        guard=True,
        convert="agents",
        codes=("AGENTS",),
    ),
    ToolProfile(
        tool="gemini-cli",
        config=(".gemini/settings.json", "GEMINI.md"),
        audit="report-only",
        fix="none",
        align=False,
        guard=False,
        convert="",
        codes=("GEMINI", "RENDER"),
    ),
    ToolProfile(
        tool="cursor",
        config=(".cursor/rules/", ".cursorrules"),
        audit="report-only",
        fix="none",
        align=False,
        guard=False,
        convert="",
        codes=("CURSOR", "RENDER"),
    ),
    ToolProfile(
        tool="github-copilot",
        config=(".github/copilot-instructions.md",),
        audit="render-only",
        fix="none",
        align=False,
        guard=False,
        convert="",
        codes=("RENDER",),
    ),
    ToolProfile(
        tool="windsurf",
        config=(".windsurfrules",),
        audit="render-only",
        fix="none",
        align=False,
        guard=False,
        convert="",
        codes=("RENDER",),
    ),
)


class ToolRegistry:
    """Read access to PROFILES, as JSON-ready data or a Markdown table."""

    @staticmethod
    def as_json() -> dict:
        return {
            "tool_registry_schema_version": REGISTRY_SCHEMA_VERSION,
            "tools": [profile.as_dict() for profile in PROFILES],
        }

    @staticmethod
    def markdown_table() -> str:
        rows = [
            "| Tool | Config read | Audit | Fix | Align | Guard | Convert |",
            "| ---- | ----------- | ----- | --- | ----- | ----- | ------- |",
        ]
        for p in PROFILES:
            config = ", ".join(f"`{c}`" for c in p.config)
            yes_no = {True: "yes", False: "no"}
            rows.append(
                f"| {p.tool} | {config} | {p.audit} | {p.fix} | {yes_no[p.align]} | {yes_no[p.guard]} | {p.convert or '-'} |"
            )
        return "\n".join(rows)
