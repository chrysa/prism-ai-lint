# prism-ai-lint

[![Tests](https://github.com/chrysa/prism-ai-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/chrysa/prism-ai-lint/actions/workflows/ci.yml) [![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) [![Quality Gate](https://sonarcloud.io/api/project_badges/measure?project=chrysa_agent-config-lint&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=chrysa_agent-config-lint) [![Coverage](https://sonarcloud.io/api/project_badges/measure?project=chrysa_agent-config-lint&metric=coverage)](https://sonarcloud.io/summary/new_code?id=chrysa_agent-config-lint) [![Docs](https://img.shields.io/badge/docs-user%20guide-blue)](https://chrysa.github.io/prism-ai-lint/)

**Linter, fixer and guard for AI coding-agent configuration.** Validates permissions, instructions, hooks, MCP servers, skills and subagents; flags security, token cost and correctness issues; repairs safely. Native support for Claude Code and Codex (OpenAI), plus Cursor, Windsurf and others.

## 30-second pitch

Agent config drifts. prism-ai-lint catches three problems:
- **Security**: permission rules that silently allow too much, committed keys, broken hooks, missing gitignore. Only tightens, never loosens.
- **Tokens**: everything in your instructions, rules, skills and MCP is re-sent per request. prism-ai-lint estimates it, names the biggest killers, suggests concrete cuts.
- **Correctness**: deprecated keys, invalid shapes, duplicates, config in the wrong scope.

For individuals: run it to secure and cheapen your setup. For teams: share one `.prism-ai-lint.toml` policy, run `--guard` as a hook, wire into CI.

## What it covers

Settings, permissions, hooks, helpers, MCP servers, instruction files (`CLAUDE.md`, `AGENTS.md`), rules, skills, subagents, commands, output styles, plugins, keybindings, GitHub Actions workflows, misplaced files, and Anthropic API keys. Also checks `.github/copilot-instructions.md` (Copilot), `.cursorrules` (Cursor), `.windsurfrules` (Windsurf), and `GEMINI.md` (Gemini CLI).

**Codex** (`~/.codex` or `$CODEX_HOME`, and a project `.codex/`): `config.toml` (keys, sandbox, approvals, permission profiles, MCP servers, secrets, effort), `hooks.json` and inline `[hooks]`, `.rules` files, custom agents (`.codex/agents/*.toml`), skills (`.agents/skills`) and the `AGENTS.md` chain. `--align` compares Claude Code and Codex and mirrors what is safe to mirror.

Two layers: `prism-ai-lint.py` for deterministic checks (safe to run in CI), and an optional guarded agent session (`/config-audit`) for judgment calls.

**Pure Python, no runtime dependencies.** Python >= 3.13; PyYAML optional.

## File layout

- `prism-ai-lint.py` — CLI entry point
- `prism_ai_lint/` — engine (`_engine.py` + thematic checkers)
- `prism-ai-lint.example.toml` — default policy; copy to `.prism-ai-lint.toml` to customize
- `skills/config-audit/` — optional guarded agent workflow
- `tests/` — pytest suite (400+ tests)
- `examples/plugins/` — sample custom check

## Documentation

**User guide: <https://chrysa.github.io/prism-ai-lint/>** (install, token savings, checks, configuration, CI, guarded sessions, Claude Code and Codex).

For maintainers:

- [ARCHITECTURE.md](ARCHITECTURE.md) — engine map and data flow
- [CLAUDE.md](CLAUDE.md) — working contract (for Claude Code / agents)
- [docs/FIXER_POLICY.md](docs/FIXER_POLICY.md) — safety guarantees
- [DECISIONS.md](DECISIONS.md) — design choices
- [TESTING.md](TESTING.md) — test strategy

## Install

No runtime dependencies (Python >= 3.13).

### With pip (PyPI)

```sh
pipx install prism-ai-lint        # or: pip install prism-ai-lint
prism-ai-lint --help
```

### With Docker

```sh
docker run --rm -v "$PWD:/w" chrys4/prism-ai-lint .
```

The image runs as a non-root user and lints the mounted directory.

### With pip (from GitHub)

```sh
pip install "git+https://github.com/chrysa/prism-ai-lint@vX.Y.Z"   # a release tag
prism-ai-lint --help
```

### From source (git clone)

Clone the repo (the CLI `prism-ai-lint.py` imports the engine from the `prism_ai_lint` package) and run it:

```sh
git clone https://github.com/chrysa/prism-ai-lint && cd prism-ai-lint
./prism-ai-lint.py --help
```

For a shorter invocation from anywhere when running from source, add an alias:

```sh
alias prism-ai-lint='python3 /path/to/prism-ai-lint/prism-ai-lint.py'
```

Running it with no arguments prints the help, including the effective defaults.
Optional companions it uses when present: the `claude` CLI and `llmtrim` (`--no-cli`
to skip both), and `rtk` (`--no-rtk` skips only RTK).

## Quick start

```sh
prism-ai-lint .                    # read-only scan
prism-ai-lint . --fix              # apply repairs (backup in ~/.cache/prism-ai-lint/)
prism-ai-lint . -i                 # interactive review: pick what to fix
prism-ai-lint . --generate         # preview generated config
prism-ai-lint . --generate --fix   # generate + lint + repair
prism-ai-lint . --user --fix       # include user scope (~/.claude, ~/.codex)
prism-ai-lint . --align            # what Claude Code and Codex do not share
prism-ai-lint . --align --fix      # mirror deny/ask rules and the guard between them
```

**Output**: brief report (findings, detected stack, token estimate, next steps). Add `--details` for full per-file findings with `→ fix` actions. Add `-v` for logs, `-q` for errors only, `--format json` for machines.

## Common options

| Option | Effect |
|---|---|
| `-i` | Interactive: pick what to fix (reversible; `restore.sh` undoes) |
| `--fix` | Apply repairs and re-scan until stable |
| `--generate` | Generate missing config for the detected stack |
| `--user` | Include user scope (`~/.claude`, and `~/.codex` when present) |
| `--align` | Also report Claude Code ↔ Codex gaps (section 5 of the brief); with `--fix`, mirror deny/ask rules and the guard hook (tightening only) |
| `--details` | Full per-file report with `→ fix` actions |
| `--diff` | Show diff of changes |
| `--audit` | Strictly read-only: report findings and list every file `--fix --generate` would change; exit 1 when anything is pending (CI drift check) |
| `--report FILE` | Also write a Markdown report (profile, findings, fixed / needs a decision, next command) to FILE; refused inside a scanned repo |
| `--allow-deletions` | With `--full-yes`/`--force` and no terminal (CI, cron), also remove the duplicate files the review recommends; without it an unattended run keeps every file |
| `--force` | Like `--full-yes --generate`, and regenerate from scratch every file the tool generates (hooks, skills, subagents, generated settings keys), backups kept. Existing `deny`/`ask` rules and guard hooks are kept, `CLAUDE.md`/`AGENTS.md`/`.mcp.json` untouched; refused with `--audit` |
| `-v` | Logs; `-vv` includes doc refs; `-vvv` is debug |
| `-q` | Errors only |
| `--strict` | Exit 1 on warnings (for CI) |
| `--format json` | Machine-readable output, schema in [docs/json-output.md](docs/json-output.md) |

**More**: `--policy FILE`, `--catalog FILE`, `--plugin-dir DIR` (trusted check plugins; current-directory plugins load only after an interactive yes, see [docs/user/plugins.md](docs/user/plugins.md)), `--guard`, `--dump-reference`, `--print-policy`, `--list-plugins`, `--list-tools` (what audit/fix/align/guard/convert do per agent tool, see [docs/tool-registry.md](docs/tool-registry.md)), `--usage` (measured token use of recent sessions, see [docs/user/tokens.md](docs/user/tokens.md)), `--restore [DIR]`, `--no-cli`, `--no-rtk`, `--no-scaffold`, `--no-update-check`, `--graphify`, `--rtk-report`, `--report-issue`.

`--report-issue` prints an anonymized Markdown body for the findings that have no automatic fix (paths, hosts, e-mails, URLs, names and quoted values replaced by stable tokens; secrets removed). It is a local preview: nothing is ever sent. Forbid it with `PRISM_AI_LINT_REPORTING=off` or `[reporting] mode = "off"`.

Run it on a folder of repositories to see what no single project shows: `PORTFOLIO_COPIED` reports a pack of agents or skills copied identically into many projects, with its cost per session and how far the copies have drifted.

Token-saving signals (info): `PDF_HEAVY` (a large PDF the agent can load; export it to text) and `COMPRESSION_DOUBLE` (rtk, llmtrim or a local gateway stacked on the same traffic). `INSTR_GENERATED_LOADED` (a large generated file such as an agent registry, loaded in every session).

Exit codes: `0` clean, `1` errors/warnings (`--strict`), `2` usage or guard block.

## Pre-commit hook

Add to `.pre-commit-config.yaml`:

```yaml
- repo: https://github.com/chrysa/prism-ai-lint
  rev: vX.Y.Z  # a release tag; `pre-commit autoupdate` picks the latest
  hooks:
    - id: prism-ai-lint
```

Runs only when agent config changes (`.claude/`, `CLAUDE.md`, `AGENTS.md`, `.mcp.json`, `.prism-ai-lint.toml`, workflows...). Read-only: it never runs `--fix`, never calls external CLIs, and blocks the commit on errors only, listing each with its `→ fix`. Run it on demand with `pre-commit run prism-ai-lint --hook-stage manual`.

## Features

**Detection**: stacks (Python, Node, React, Docker, Kubernetes, Terraform, etc.) and the project profile (CLI, library, app, infra, config-only...), shown in every report and used by `--generate`. `--generate` does not copy a skill or agent into a project when your user scope already has one with that name (reported as `GENERATE_SKIPPED`); set `[generate] skip_user_duplicates = false` to copy it anyway.

`--generate` also writes `model = "haiku"` and `effortLevel = "low"` into a project's `.claude/settings.json` when it has none (the cheapest session). A value already set is never changed. Set `[generate] default_model` or `default_effort` to `""` to disable, or to another known alias or level to change it.

Generated permissions follow the detected stack: no Node cache rules for a Python project, the external-action `ask` rules stay in every project.

A scaffolded `AGENTS.md` (only when the project has no instruction file) ends with a five-line "Working style" section; `[instructions] baseline_guidelines = false` turns it off.

**Generation**: `.claude/settings.json`, hooks (formatter after edits, a `Read` size guard that refuses whole-file reads above `read_guard_kb`, a `PreCompact` git snapshot, a `SessionStart` git summary; each can be turned off in `[generate]`), skills (`/check`, `/review-changes`), subagents (`/test-runner`, `/security-auditor`), MCP servers, `.gitignore` secrets block, `CLAUDE.md` / `AGENTS.md` skeletons.

**Optimization**: duplicates, families, long descriptions, token estimate, restructuring proposals (pack → plugin, skill → plugin, procedure → skill).

**Interactive review** (`-i`): remove duplicates, park subagent packs, shorten descriptions, switch Opus → Sonnet, run MCP setup. Everything reversible with `restore.sh`.

**Guarded session**: `/config-audit` workflow for judgment calls; every edit checked with `--guard`; loosening blocked.

**CI-friendly**: JSON output, no human prompts, backups, exit codes, self-check.




## Generation

Scans stacks (Python, Node, React, Docker, Kubernetes, Terraform, GitHub, Sentry, Supabase) then generates only what's missing. Existing rules, hooks and servers left alone.

Generates: `.claude/settings.json` (with allow/ask/deny rules tuned to your stack), hooks (`format.py`), skills (`/check`, `/review-changes`), subagents (`/test-runner`, `/security-auditor`), `.mcp.json`, `.gitignore` secrets block, `CLAUDE.md` / `AGENTS.md` skeletons, `pre-compact.sh` hook.

Tune generation in `.prism-ai-lint.toml` `[generate]` section: which skills/agents/MCP, safe/gated Makefile targets, extra allow/ask/deny, rtk exclusions.

## What it checks

**Settings**: JSON format, `$schema`, deprecated keys migrated, secrets removed, `.local.json` gitignored.

**Permissions**: rule syntax, legacy tools, allow rules that are dead or too loose, deny rules for secrets, rtk routing, rtk/non-rtk twins.

**Hooks**: event names, handler types, missing scripts, script permissions, gating scripts (must exit 2), `mcp__server` matchers that match nothing.

**Instructions**: size (200-line target), `@imports` (missing, circular, external), `AGENTS.md` import rules, `CLAUDE.md` and `AGENTS.md` holding the same lines with no import between them (`INSTR_CROSS_TOOL_COPY`), a project skill repeating those lines (`SKILL_REPEATS_INSTRUCTIONS`), skills or subagents sharing one description (`DESCRIPTION_DUPLICATE`), a directive and its exact opposite in always-loaded files (`INSTR_CONTRADICTION`), auto-memory `MEMORY.md` size.

**MCP**: shape, command/args, secrets replaced by `${VAR}`, server count.

**Skills/subagents/commands**: frontmatter, `trigger` copied to `when_to_use`, descriptions (1536-char cap when listed), 500-line body, bodies over 200 lines that reference no supporting file (`skills.disclosure_lines`), side-effect skills without `disable-model-invocation`, duplicates, families.

**Rules**: invalid `paths` patterns, frontmatter on line 1.

**Plugins**: manifest (name, version, metadata), component paths, `enabledPlugins` and `extraKnownMarketplaces` in settings.

**Mods** (plugins whose `hooks/hooks.json` lists `modules`): each module exists inside the plugin and exports `register`; the manifest `types` contract exists and is declared when the module uses `$.state`; reports (never fixes) a module that runs processes (`$.process`), writes files (`$.fs`), calls a model, or rewrites a `tool.call` with `next({ ...e })`; info when no `*.test.ts` exists.

**Hook scripts**: a script run through an interpreter (`node x.cjs`, `python3 x.py`, `bash x.sh`, or `command: bash` with the script in `args`) is checked for existence like a direct script; a relative one is anchored with `${CLAUDE_PROJECT_DIR}` on `--fix`.

**Environment switches** (`env` block and `sandbox` of a settings file, report only, never edited): variables that turn off a safety prompt or protection (`CLAUDE_CODE_DISABLE_DANGEROUS_RM_TIMEOUT`, `CLAUDE_CODE_DISABLE_ADMIN_ENV_UNION`, ...) and `sandbox.enableWeakerNestedSandbox` are warnings; deprecated or no-op variables, output caps raised above the default (`BASH_MAX_OUTPUT_LENGTH`, `MAX_MCP_OUTPUT_TOKENS`, `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS`) and a 1 h cache TTL are info.

**Instruction files and listing** (report only): `INSTR_DEAD_REF` lists the `make`/`npm run` commands and repo-relative files that `CLAUDE.md`, `AGENTS.md` and `.claude/rules` name but that do not exist (a path is judged only when its first directory exists, a Makefile with `include` or a package without scripts is not judged). `TOKEN_LISTING_BUDGET` flags a skill listing above about 2000 tokens per turn, naming the biggest skills that could set `disable-model-invocation: true`, and subagent descriptions above 15000 tokens.

**Design contracts** (optional `DESIGN.md`, root or nested, report only, never edited): `DESIGN_UNREFERENCED` (no instruction file points to the contract, and agents never load `DESIGN.md` by its name), `DESIGN_ALWAYS_LOADED` (an always-loaded file `@`-imports it into every session), `DESIGN_DEAD_LINK` (a local Markdown link resolves to nothing, judged from the contract's own folder), `DESIGN_LONG` (past the on-demand budget, 400 lines / ~10000 tokens) and `DESIGN_EXTERNAL` (a symlink out of the project, not read). Its `@` imports and the commands it names are checked like an instruction file's, commands against the nearest `Makefile` / `package.json`. For projects with a user interface only: `DESIGN_ABSENT` (no contract, local or linked), `DESIGN_SECTION_MISSING` (opt-in through `[design] sections`), `DESIGN_RULE_UNTESTED` (an accessibility rule no tool checks) and `DESIGN_CONTRADICTION` (a CSS token with another colour in the stylesheets); `--generate -i` proposes an outline. No check judges the design itself.

**MCP and subagent loading** (report only): `MCP_RESERVED_NAME` (a server named like one the app reserves), `MCP_WHITESPACE` (leading or trailing whitespace, or a zero-width space, in a command, url, argument, env value or header: it is not trimmed), `AGENT_NAME_SKIPPED` (a subagent name that starts with `-`, contains `:` or is over 256 characters is skipped at load).

**Prompt-engineering hooks** (`.claude/ape/ape_hook.py`, report only): `APE_UNWIRED` (script present, no `UserPromptSubmit` hook runs it), `APE_DEAD_WIRING` (hook runs a missing script), `APE_STDIN_RAW` (the script reads stdin as text, but the hook input is JSON, so its triage never matches and the whole spec is injected on every prompt), and `HOOK_BROAD_MATCH` (a `UserPromptSubmit` shell hook that tests the whole input for a `/word` substring and so fires on any prompt that mentions such a path).

**Files never skipped in silence**: a config file that is not a regular file (device, pipe) or is larger than 5 MB is not read, and `FILE_NOT_SCANNED` says so instead of treating it as clean.

**Permission rules, marketplaces, other tools and headless CI** (all report only): `TASK_RULE_UNKNOWN_AGENT` (a `Task(Name)` rule targets a subagent not defined here, so it acts on nothing), `PLUGIN_SOURCE_UNPINNED` (a marketplace fetched from a moving branch), `GEMINI_AUTO_APPROVE` / `GEMINI_TRUST_OFF` / `GEMINI_HOOKS_ON` (`.gemini/settings.json`), `CURSOR_RULE_NO_FRONTMATTER` / `CURSOR_RULE_ALWAYS_LARGE` (`.cursor/rules/*.mdc`), and `HEADLESS_SKIP_PERMISSIONS` / `HEADLESS_NO_PERMISSION_MODE` (a workflow runs `claude -p` with every check off, or with no permission mode or allow rule).

**Per product surface** (all report only; a literal credential is located, never echoed): `VSCODE_CLAUDE_BYPASS` (the Claude Code extension starts with permission checks off, from `.vscode/settings.json`), `CLAUDE_ACTION_UNPINNED` (`anthropics/claude-code-action` or `openai/codex-action` on a moving tag), `CLAUDE_ACTION_OPEN_USERS` (`allowed_non_write_users: *`), `AGENT_CLI_UNPINNED` (`@anthropic-ai/claude-code` or `@openai/codex` installed from `latest`, or with no version, in `package.json`, a Dockerfile, a devcontainer, a Makefile or a workflow), and `CODEX_TRUST_BROAD` (`trust_level = trusted` on `/` or a home directory). `HEADLESS_SKIP_PERMISSIONS` also covers the action.

**Other files**: misplaced files (`.claude.md`, `mcp.json`, flat skills), GitHub Actions workflows (permissions, credentials, unrestricted Bash), Anthropic API keys anywhere, attribution (assistant signatures).

**Codex** (report only; TOML is never rewritten): invalid TOML, unknown or deprecated keys (`CODEX_UNKNOWN_KEY`, `CODEX_DEPRECATED_KEY`), keys Codex ignores in a project file (`CODEX_PROJECT_IGNORED`), `danger-full-access` (`CODEX_SANDBOX_FULL_ACCESS`) and full access with `approval_policy = "never"` (`CODEX_NO_GUARDRAILS`, error), invalid approval or sandbox values, permission profiles (`dangerously_*`, invalid `extends`), MCP servers (shape, unknown fields, command not found, literal secrets, too many enabled), hooks (unknown event, skipped `prompt`/`agent` handler, `$CLAUDE_PROJECT_DIR` in a Codex hook, relative `.codex/` path, `SessionEnd` timeout above 3 s, `hooks.json` plus inline `[hooks]`, hooks turned off), `.rules` files (`allow` on an external action such as `git push` — `decision` defaults to `allow` — or on a shell or runner; unreadable rules), custom agents without `name`/`description`/`developer_instructions`, skills without `name`/`description`, `AGENTS.override.md` hiding `AGENTS.md`, `AGENTS.md` above `project_doc_max_bytes` (32 KiB), and a default `model_reasoning_effort` above `[codex] max_effort`.

**Claude Code ↔ Codex (`--align`)**: instructions Codex never reads (`CLAUDE.md` without `AGENTS.md`, lines outside the `@AGENTS.md` import, `@imports` inside `AGENTS.md`, `.claude/rules`), user instructions that differ, Claude Code deny/ask rules with no Codex `forbidden`/`prompt` rule and the reverse, `Read()` denies Codex does not apply, Codex credentials (`~/.codex/auth.json`) readable by Claude Code, the guard hook on one side only, and MCP servers, skills, subagents or effort that differ. `--align --fix` writes only tightening changes: `.codex/rules/prism-ai-lint.rules` (`forbidden`/`prompt` rules), Claude Code `deny`/`ask` rules, `Read(~/.codex/auth.json)` deny, and the guard hook (a new `.codex/hooks.json`, which Codex asks you to trust in `/hooks`). MCP servers, skills, subagents and instructions are reported with the next step, never copied.

**rtk**: installation, hook present, permission routing.

**llmtrim**: route agents present and binary available.

## Guarded audit workflow

For judgment calls and doc drift, use the `/config-audit` skill:

```sh
cp -r skills/config-audit <repo>/.claude/skills/  # or ~/.claude/skills/
prism-ai-lint --session-settings /tmp/audit.json
claude --settings /tmp/audit.json  # then /config-audit
```

Every edit checked by `prism-ai-lint --guard` (PreToolUse hook); loosening blocked. The same hook works for Codex (`matcher = "Bash|apply_patch"`): `apply_patch` edits are rebuilt from the file on disk and judged like a Write; a patch the guard cannot read, or that does not apply exactly once to a guarded file, is blocked. Codex files are guarded too: `config.toml` and custom agents (sandbox, approvals, network, MCP, hooks, trust, risky features), `hooks.json`, `.rules` (new `allow`, weakened `forbidden`/`prompt`), `.agents/skills`, and `auth.json` / `requirements.toml` are protected. Guard blocks: adding allow rules, removing deny/ask, extending tools, adding attribution, code-executing plugins, permission bypasses, edits to critical files, or edits to the linter itself (the whole `prism_ai_lint` package).

## Customization

Copy `prism-ai-lint.example.toml` to `.prism-ai-lint.toml` and keep only what you change. The file of a repository counts for that repository only; for your own files, pass `--policy FILE` ([docs/user/configuration.md](docs/user/configuration.md)).

**Main knobs**: `permissions.require_rtk`, `permissions.rule_style` (keep/space/colon), `skills.gate_side_effects`, `instructions.claude_md_import`, `scaffold.*`.

**CLI defaults** (`[flags]`, in `.prism-ai-lint.toml` of the current directory): `strict`, `no_cli`, `no_history`, `verbose`, `format`, `details`, `diff`, `lang`, `min_level`... Options that write or approve (`fix`, `generate`, `interactive`, `full_yes`, `user`) are refused: pass them on the command line, which always wins.

**Repository-specific rules**: `[critical] extra_files` adds files that need human validation in guarded sessions (repo-relative paths); `[profile] standards_markers` lists paths that mark a standards repository.

**Token checks** (`[tokens]`): preferred model, heavy models (flagged when default), subagent model, max effort level.

**Scopes** (`[scopes]`): where skills/agents/commands/MCP should live (project, user, local).

Print defaults: `prism-ai-lint --print-policy` or `prism-ai-lint --print-catalog`.

## Extending with a catalog

Export, edit, and feed back the reference data and check metadata:

```sh
prism-ai-lint --print-catalog > prism-ai-lint.catalog.yaml
# edit it (add new keys/events/tools, change severities, override `→ fix` actions)
prism-ai-lint . --catalog prism-ai-lint.catalog.yaml
```

Catalog needs PyYAML (`pip install 'PyYAML>=6'`); without it, `--catalog` degrades gracefully.

## Custom checks (plugins)

Add a `.py` file in `<repo>/.prism-ai-lint/plugins/` or any `--plugin-dir`:

```python
def register(api):
    @api.check("MY_RULE", scope="project")
    def _rule(ctx):
        if ctx.path("forbidden.txt").is_file():
            ctx.add(
                "warn",
                "MY_RULE",
                ctx.path("forbidden.txt"),
                "forbidden.txt must not be committed",
                action_en="delete it or add it to .gitignore",
            )
```

`ctx` has: `root`, `path(*parts)`, `read(path)`, `glob(pattern)`, `add(level, code, path, message, action_en=…, action_fr=…)`. Findings flow into the report and obey `--catalog`. See [`examples/plugins/example_check.py`](examples/plugins/example_check.py).

## Development

```sh
make check          # lint + typecheck + test
make test
make lint
make format
make selfcheck      # run prism-ai-lint on its own repo
```

CI runs Python toolchain directly (no `make`): `ruff`, `mypy`, `pytest`, self-check.

## Limits

- Reference data is a snapshot (2026-12); each group carries its source page and date (`--dump-reference`), and `REFERENCE_STALE` reports groups older than `[freshness] max_age_days` (120). Unknown keys are flagged as info, never errors.
- Codex snapshot: 2026-11 (config reference, `config-schema.json`, hooks, rules, subagents, AGENTS.md and skills pages). A Codex hook that crashes or times out does not block the tool call: the guard can only fail closed on errors it catches (exit 2).
- Guard's shell check is heuristic; rely on the sandbox for OS-level boundary.
- Permission rules alone are not a security boundary; the sandbox is.

## Fully automated repair

```sh
prism-ai-lint . --full-yes --allow-deletions   # same without a terminal, duplicate files removed too
prism-ai-lint . --full-yes   # runs --fix, accepts all local interactive actions
```
