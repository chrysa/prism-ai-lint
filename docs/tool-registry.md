# Tool registry (`--list-tools`)

`prism-ai-lint --list-tools` prints, for every agent tool prism-ai-lint knows, the files it reads and what each
mode does for it. `--list-tools --format json` prints the same data, versioned by `tool_registry_schema_version`
(currently `1`). The data lives in `prism_ai_lint/tool_registry.py`; `tests/test_tool_registry.py` fails when this
table, the hint table or the conversion adapters disagree with it, and checks that `--fix` leaves the files of
every tool marked `fix: none` untouched.

Columns:

- **Audit**: `full` (settings, permissions, hooks, MCP, skills, subagents, instructions), `report-only` (named,
  never edited), `render-only` (its instruction file is linted as an always-loaded render of `AGENTS.md`).
- **Fix**: `tighten` (`--fix` repairs, never loosening, see [FIXER_POLICY.md](FIXER_POLICY.md)), `align-only`
  (written only by `--align --fix`: mirrored `deny`/`ask` rules and the guard hook) or `none`.
- **Align**: part of the `--align` Claude Code <-> Codex parity check.
- **Guard**: the `--guard` PreToolUse hook judges edits to its configuration.
- **Convert**: the `--convert-to` / `--convert-from` adapter that serves it.

<!-- tool-registry:start -->
| Tool | Config read | Audit | Fix | Align | Guard | Convert |
| ---- | ----------- | ----- | --- | ----- | ----- | ------- |
| claude-code | `CLAUDE.md`, `.claude/settings.json`, `.claude/settings.local.json`, `.claude/rules/`, `.claude/skills/`, `.claude/agents/`, `.claude/commands/`, `.mcp.json`, `<config dir>/` | full | tighten | yes | yes | claude |
| codex | `AGENTS.md`, `AGENTS.override.md`, `.codex/config.toml`, `.codex/rules/`, `.codex/hooks.json`, `~/.codex/` | full | align-only | yes | yes | codex |
| agents-md | `AGENTS.md` | full | none | no | yes | agents |
| gemini-cli | `.gemini/settings.json`, `GEMINI.md` | report-only | none | no | no | - |
| cursor | `.cursor/rules/`, `.cursorrules` | report-only | none | no | no | - |
| github-copilot | `.github/copilot-instructions.md` | render-only | none | no | no | - |
| windsurf | `.windsurfrules` | render-only | none | no | no | - |
<!-- tool-registry:end -->

A tool missing here is not checked. Adding one means a checker with its own finding codes first, then a row.
