# Configuration

prism-ai-lint reads `.prism-ai-lint.toml` at the root of each scanned repository. Start from the defaults
and keep only what you change:

```sh
prism-ai-lint --print-policy > .prism-ai-lint.toml
```

## Which file counts

- The file of a repository counts for that repository only, also when several are scanned together.
- Your own files (`--user`, and your items in the `-i` review) follow `--policy FILE`, or the policy of your home or
  config folder when that folder is scanned, else the built-in defaults. `--policy FILE` counts everywhere.
- A file that cannot be read is reported as `POLICY_INVALID` and the built-in defaults apply. A value of another kind than
  the default one is left out with a warning. With `--policy`, a missing or broken file stops the run (exit code 2).

## Main tables

| Table | What it controls |
|---|---|
| `[tokens]` | always-loaded budget, preferred / heavy / subagent models, maximum effort level |
| `[instructions]` | size targets, style checks, filler phrases, `vague_wording_min` |
| `[permissions]` | rtk routing, rule style, external-action prefixes (always `ask`), required deny rules |
| `[skills]` | portability, gating of side-effect skills |
| `[scopes]` | where skills, agents, commands, MCP servers and secrets may live |
| `[generate]` | what `--generate` creates: skills, agents, MCP servers, extra allow/ask/deny |
| `[critical]` | `extra_files`: repository files that need human validation in guarded sessions |
| `[profile]` | `standards_markers`: paths that mark a standards repository |
| `[design]` | `path` of the design contract (default `DESIGN.md`) and `sections` to expect in it (default none), for projects with a user interface |
| `[freshness]` | `max_age_days` (default 120): report embedded reference data older than this; `0` turns the check off |
| `[codex]` | Codex linting on or off, maximum `model_reasoning_effort`, extra `config.toml` keys; see [Claude Code and Codex](codex.md) |

## CLI defaults: `[flags]`

`[flags]` in the `.prism-ai-lint.toml` of the current directory sets command-line defaults. Only
options that never write are accepted:

```toml
[flags]
strict = true
no_cli = true
details = true
format = "json"
```

Accepted: `strict`, `no_history`, `no_cli`, `no_rtk`, `no_update_check`, `no_scaffold`,
`details`, `all`, `diff`, `quiet`, `verbose`, `format`, `lang`, `min_level`. Options that write
or approve (`fix`, `generate`, `interactive`, `full_yes`, `user`, `approve_conversion`,
`plugin_dir`, `policy`) are refused with a warning: pass them on the command line. The command
line always wins.

## Editable catalogue

```sh
prism-ai-lint --print-catalog > prism-ai-lint.catalog.yaml   # needs PyYAML
prism-ai-lint . --catalog prism-ai-lint.catalog.yaml
```

The catalogue extends the reference sets (new settings keys, hook events, tools, fields) and
overrides any check's severity (`error` / `warn` / `info` / `off`) or `→ fix` text.
