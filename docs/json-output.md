# JSON output (`--format json`)

`prism-ai-lint <repo> --format json` prints one JSON object on stdout. Its shape is versioned by
`feedback_schema_version` (currently `1`). A new field may be added without a version bump; removing
or renaming a field, or changing its type, bumps the version. `tests/test_json_output_doc.py` fails
when the keys below and the real output disagree.

## Top level

| Key | Type | Meaning |
| --- | ---- | ------- |
| `feedback_schema_version` | int | Version of this shape |
| `reference_observed` | string | ISO date of the reference group compared with the docs the longest ago |
| `cli_version` | string or null | Claude Code CLI version found, null when not probed |
| `repositories` | list of strings | Scanned repositories |
| `project_profiles` | list of objects | Detected profile per repository (see below) |
| `desktop_compatibility` | list | Cross-OS desktop findings context |
| `findings` | list of findings | Every finding still present |
| `fixed` | list of findings | Findings a `--fix` run removed (`status: "fixed"`) |
| `not_fixed` | list of findings | What is left for a human |
| `would_fix` | list of findings | Without `--fix`: what `--fix` would repair (`status: "would_fix"`) |
| `applied` | list of strings | Changes written by this run |
| `pending_changes` | list of strings | Changes `--fix` would write |
| `hints` | object | Per code: `why` and `ref` (doc link) |
| `fix_mode` | bool | Whether this run applied repairs (`--fix`); not the per-finding `fix_mode` |
| `backups` | list of strings | Backup directories of this run |
| `token_budget` | object or null | Estimated tokens per session and levers |
| `restructure` | list of objects | Proposed restructurings: `kind`, `title`, `tokens_per_session` |
| `rtk` | object or null | rtk integration state |
| `stats` | object | `checked` (counts per artifact kind) and `by_category` |

## Finding

| Key | Type | Meaning |
| --- | ---- | ------- |
| `level` | string | `error`, `warn` or `info` |
| `code` | string | Stable finding code, e.g. `IMPORT_MISSING` |
| `path` | string | File or directory concerned |
| `message` | string | What is wrong, in one line |
| `fixable` | bool | `--fix` can repair it |
| `status` | string | `open`, `fixed` or `would_fix` |
| `category` | string | Grouping used by the text report |
| `fix_mode` | string | `auto` (`--fix`), `interactive` (`-i` review) or `manual` |
| `evidence` | object | `path` and `message` the finding is based on |
| `manual_reason` | string or null | Why a human must decide, when `fix_mode` is `manual` |
| `next_action` | string | The next command or decision |

## Project profile

`path`, `kind` (detected stack), `confidence` (`low`, `medium`, `high`), `signals` (evidence),
`desktop` (`detected`, `frameworks`, `evidence`) and `adaptation` (the rules applied for this
profile, e.g. `never_loosen: true`). A low confidence means checks that depend on the stack
prefer `info` over `warn`.
