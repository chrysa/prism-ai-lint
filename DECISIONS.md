# Decisions

Why the project is the way it is — the rationale an agent would otherwise re-derive (or
undo) each session. History of *what* changed is in [CHANGELOG.md](CHANGELOG.md); this file
records *why*. Newest first. Each entry: decision, why, and what would reverse it.

## D-059 · A scan runs nothing that the repository names, and prints what its names hide
Every git call goes through `GitRunner`, and those of a scan through `ScanGit`: file monitor and signature check off, no
protocol allowed. Each name or text of a scanned file passes `printable` (one line) or `printable_lines` (a diff) before
it reaches the terminal: a line break, an escape, an invisible or a direction mark, and a letter that shows nothing,
appear as `?`. `home_path` and
`short_path` do it by themselves. **Why:** the settings of a repository can name programs, which git starts for a mere
question; a clone does not bring these settings, an archive or a shared folder does. A folder name could add a line of
advice to the review. **Cost:** a partial clone is not completed during a scan, and some emoji show a `?`.
**Reverse when:** never; a new output mode joins `tests/test_terminal_text.py`.

## D-058 · A review action is checked as a whole, and its undo is on disk before it
Every change of the `-i` review goes through `ReviewMover` (items) or `ReviewWriter` (texts). Sources, destinations,
write scope (D-051), access rights, the new text and the registry files of a plugin are all checked before the first
change, so a refused action leaves everything in place and the review goes on. Nothing is replaced: a taken name gets
another name or a refusal. A generated plugin is always a new one: items that joined a plugin the user has enabled
would load in every project. A family has the items of one folder only: one agent of a repository made a family of two
agents of the user, and took them along. A JSON file to rewrite is read by `JsonObjectFile`, which refuses anything
but an object. The undo command is in `restore.sh` before the change it undoes. The script runs the last action first, leaves alone a
place that holds something else since then, and keeps each text that it replaces. It marks each finished step, so a
second run does the rest and nothing twice, and a step waits for the later steps of the same place. Every write gives a
file all of its new content or leaves it as it was (`WholeFile`), for `--fix` as well. **Why:** through a linked folder the
review moved files out of the scan. An unreadable `settings.json` was taken for an empty one and written back without
its `deny` rules. Two sections of one title lost one of them. With the undo commands in the order of the actions, a file
changed twice did not come back. A folder name with a quote ran as a command in `restore.sh`. A second run of the script
removed an original skill that the first run had given back. A full disk left a cut instruction file.

A scanned repository can be hostile, so it decides nothing about the files of the user. A link that it ships must not
lead out of it, for `--fix` as for `-i` (`WriteScope`): the config dir of the user is a write root too, and a linked
`.claude` had it rewritten. The links on a path are followed one by one, because the user can link, or clone, a repository
that ships the next link. `Report.repairs_of` notes the repository of each repair and the gate keeps it there, so a
marketplace source, a hook command or `core.hooksPath` that names another folder gets a finding, not a write. Its policy
file counts for that repository only (`ScanPolicies`): the first file found used to decide for the whole scan, so one
repository could give another one an `allow` rule, or a baseline without `deny` rules. The files of the user, and what no
single repository decides, follow `--policy`, a scanned home or config folder, else the built-in defaults. An item of
the user is only offered for removal in a group of the user alone: two short skills met through two longer ones of a
repository, and one of them went. A file of a repository with several hard links is not written, since its other name can
lie anywhere; the user's own files keep theirs.
**Cost:** a link from one scanned repository into another one is refused too. **Reverse when:** never for the checks;
the marketplace part can go once Claude Code offers its own way to park skills and agents.

## D-057 · A grant that Claude Code ignores is reported, never made to work
`Write(src/**)`, `Bash(git:* log)`, `LS` or `Bash(rtk x)` for a command rtk does not rewrite grant nothing in `allow`.
`--fix` used to write their working form, which is a new grant. It now reports that form and leaves the rule. `deny` and
`ask` rules are still repaired, since that only tightens. Two `allow` rewrites stay because they change no grant:
`Task` → `Agent` (a documented alias) and the `rule_style` of a trailing wildcard. The same holds for frontmatter:
a misspelt `allowed_tools` or a looser `permission-mode`, and a block off line 1, a `skill.md` or a flat skill file that
carries a grant, hooks or MCP servers, are reported and left. The `tools` field of a subagent is out
of scope: it lists available tools, and each call still needs a permission. **Why:** D-001; nobody can tell a
typo from a permission that was never meant to be live. **Reverse when:** the owner accepts each grant one by one, for
example in the `-i` review.

## D-056 · The guard reads frontmatter in every YAML form, and blocks the forms it cannot read
The guard compared `key: value` lines, so a YAML list under `allowed-tools`, a quoted key, a commented
`permissionMode`, two rules recombined into a broader one, or a block that starts to work once `---` reaches line 1 went
through. `FrontmatterGrants` reads one rule as one token and lists what it cannot read. **Why:** a wrong "allow" in the
guard defeats it (D-001). PyYAML stays optional (D-003), so there is no real parser to rely on. **Reverse when:** the
standard library gains a YAML parser.

## D-055 · The code that can loosen or write has its own modules and a 90% coverage floor
Permission rules (`PermissionRule`, `RuleRepairer`, `PermissionOptimizer`), the key scan (`ApiKeyScanner`), the write
scope (`WriteScope`) and the apply step (`FixApplier`) left `_engine.py`; the engine keeps the old function names as
aliases. A list of rules that is not a list is reported (`PERM_SYNTAX`): a lone `deny` or `ask` string becomes one rule
(an object, its keys), a malformed `allow` is left as is, because turning it into a list would grant what Claude Code ignores. `--generate`
never merges into a section of the wrong type. A rule is dropped as covered only by a rule that stays, and an `allow`
rule never loses its specifier. A target is backed up only inside the write scope, and is not written without a backup. **Why:** a floor on the whole package hides an untested branch in the
few functions where a bug damages a config. **Reverse when:** never lower the floor; more modules may join it.

## D-054 · Design contract content is checked for user interfaces only, sections are opt-in (amends D-044)
D-044 stays the default: no section schema is imposed. For a project with a web, mobile, desktop or game interface
(`ProjectProfiler.ui_surfaces`), `DesignContentChecker` adds four `info` findings: `DESIGN_ABSENT` (an inherited
contract linked from an instruction file counts as present), `DESIGN_SECTION_MISSING` (only the sections listed in
`[design] sections`), `DESIGN_RULE_UNTESTED` and `DESIGN_CONTRADICTION`. The last two judge only what one adapter can
tell: accessibility tools named in `package.json` or a workflow, and hex colours of CSS custom properties. The checks of
D-044 still run on any `DESIGN.md` that exists. `[design] path` belongs to the scanned project: a path that is absolute,
leaves the project or is not Markdown is ignored. The outline is a proposal of `--generate`, never written without the
critical-content review, never over a file. One repository walk serves every design check of a run. **Why:** a missing
contract matters where there is an interface; elsewhere it is noise. **Reverse when:** these findings are ignored in
practice, or a real token or accessibility report can be read instead.

## D-053 · Reference data is sourced and dated per group, and its age is reported
`REFERENCE_SOURCES` (`_reference.py`) gives each group of documented constants its page and the date it was last
compared with it; a test fails when a documented constant has no group. `--dump-reference` prints the groups, JSON
output carries `reference_observed` (the oldest date), and past `[freshness] max_age_days` (120, `0` = off)
`REFERENCE_STALE` (info) names the stale groups. `scripts/reference_ages.py` lists them by age. The date used is UTC
today, or `SOURCE_DATE_EPOCH` for reproducible runs. Nothing is fetched at run time. The 2026-12-25 comparison added
settings keys, 14 tools, `Interrupt`, `PreSkillShellCommand` and three subagent fields, and moved the model lineup.
It also took `forceLoginMethod` and `forceLoginOrgUUID` out of `PROJECT_DEAD_KEYS`: the reference now gives them
project scope, so `--fix` was deleting a login restriction that applies. **Why:** one month constant for everything
hid that kind of drift. **Reverse when:** the vendors publish a versioned schema that can be embedded as is.
## D-052 · A static tool registry states what each mode does per agent tool
`--list-tools` (text table or `--format json`, `tool_registry_schema_version: 1`) lists claude-code, codex,
agents-md, gemini-cli, cursor, github-copilot and windsurf with the files read and the audit, fix, align, guard and
convert level of each. The data is static (`tool_registry.py`) and tested against the hint table, the conversion
adapters, `docs/tool-registry.md` and a `--fix --generate` run that must leave `fix: none` files untouched.
**Why:** the capability per tool was spread over checkers and docs; consumers (ai-config distribution, the
portfolio audit) need one versioned answer, and a claim such as "Gemini is never edited" must fail a test when it
stops being true. **Reverse when:** adapters become plugins that declare their own capabilities.
## D-051 · `--fix` writes are scope-gated and refused on stale files
`apply()` takes the write roots (scanned repositories, Claude Code config dir, Codex home). A target that resolves,
symlinks followed, outside them is not written, moved or chmodded; a file whose content differs from what the scan
read, or that can no longer be read back, is not overwritten. Both are reported as `WRITE_FAILED` with the reason. The interactive review (`-i`, its
proposals and the TUI writer) checks the same roots (`ensure_in_scope`) and skips the action with the reason.
Backup directories are created `0700`.
The guard blocks a hook payload that is valid JSON but not an object, and JSON nested past the parser's recursion
limit reads as invalid JSON instead of crashing the scan. **Why:** the SEC-01..10 matrix (audit V1) reproduced each
case: a repair followed `.claude/settings.json` to a file outside the repo, a concurrent edit was overwritten,
backups of secret-bearing files were world-readable, `[]` on stdin let the guard allow, and `[[[…` crashed the run.
A dotfiles setup that symlinks `~/.claude/settings.json` elsewhere now gets a report instead of a write: fail closed.
**Reverse when:** a write outside the scope is needed and can be shown never to loosen; then add the target to the
roots explicitly, do not drop the check.
## D-050 · `--usage` measures token use from local transcripts
`prism-ai-lint [PATH] --usage` reads the newest `--usage-sessions` (10) transcripts of the project in
`<config dir>/projects/<slug>/` and reports model calls and input / cache-read / cache-write / output tokens (one
count per API response: a response written as several records is counted once), compactions, hook-injected texts
ranked by count × size, tool output by tool, files read more than once and MCP servers that failed to connect. Read
only, offline, stdlib. Only counts, sizes, names, read paths and 60-character hook previews are shown. **Why:** the
TOKENS block estimates what is always loaded; it cannot see what hooks inject per call or what tools return.
Measuring ranks the levers (audit V1 §8: separate estimates from measurements). **Reverse when:** Claude Code
exposes the same breakdown itself, or its transcript format stops carrying usage per response.
## D-049 · Context injected on every call is reported; a hook in two scopes is a duplicate
`HOOK_CONTEXT_REPEATED` (info) reports a command hook on PreToolUse, PostToolUse, PostToolUseFailure or
UserPromptSubmit that injects text: an inline `additionalContext` (with its size in tokens), an `echo`/`printf` on
UserPromptSubmit (stdout becomes context), or a script whose source emits `additionalContext`. `HOOK_DUPLICATE_SCOPE`
(warn) reports the same event, matcher and command in user and project settings: all scopes run, so it runs twice.
Both are read only. **Why:** injected text stays in the conversation and is re-read on every later turn; one long
session (2026-11-13) carried ~975 copies of a graphify hint declared in both scopes, ~200 prompt reminders and ~135
pytest hints. **Reverse when:** Claude Code deduplicates injected context or hooks across scopes.
## D-048 · Lines repeated from an imported file are reported with their token cost
`INSTR_IMPORT_OVERLAP` (warn) reports an always-loaded instruction file (`CLAUDE.md`, `.claude/CLAUDE.md`,
`CLAUDE.local.md`) that repeats at least five significant lines (`min_duplicate_line_len`) of a file it `@imports`,
directly or transitively, inside the project. Lines in code blocks and HTML comments do not count; the message gives
the repeated lines and an estimate (bytes / 4) of the tokens loaded twice. Report only: which copy to keep depends
on who generates it. **Why:** imports load at launch with the importer, so both copies are paid every session. In
this repository and the fleet synced from shared-standards, the generated standards block sits in both `CLAUDE.md`
and the imported `AGENTS.md` (~1,550 tokens per session here, 2026-11-13 measurement). **Reverse when:** Claude
Code deduplicates imported content.

## D-047 · Model per task: judgment subagents off Haiku, mechanical ones on it
Generated `code-reviewer`, `security-auditor` and `infra-reviewer` now pin `model: sonnet`; `test-runner` keeps
`haiku`. `SUBAGENT_MODEL_UNDERSIZED` (warn) reports a security or review subagent (`review`, `audit`, `secur`,
`threat`, `pentest`, `vulnerab`) that runs on Haiku, pinned or inherited from the session default (project
`settings.local.json`, then `settings.json`, then the user settings). `TOKEN_SUBAGENT_MODEL` no longer calls a
subagent mechanical when a judgment word (review, audit, security, debug, architecture, design, quality, QA,
decision) appears, so it stops proposing Haiku for QA or debugging agents. `MODEL_LEGACY` judges ids by generation
(the pre-2025 `claude-3-*` naming, or an older version of a family whose current id is known, such as
`claude-sonnet-4-5`) and also covers `model:` in agent and skill frontmatter; a newer id than the snapshot is not
judged. **Why:** D-030 sets generated sessions to haiku, so 212 review and audit subagents in 88 fleet repositories
inherited the smallest model (2026-11-09 analysis); the legacy list missed `claude-sonnet-4-5` pinned in two skills.
D-030 stays: the session default remains the cheapest, only judgment subagents are raised. **Reverse when:** the
cheapest model is good enough for security review, or Claude Code gains per-task model routing.

## D-046 · Plugins from the scanned directory load only after consent
A scan imported every top-level `*.py` of `./.prism-ai-lint/plugins` and `./.ai-lint/plugins` (current directory)
and of `<Claude config dir>/plugins` with no consent, so running prism-ai-lint inside a cloned repository, as a
pre-commit hook or in CI on a pull request executed code that repository supplied. `PluginTrust` now decides per
directory: `--plugin-dir` and `~/.config/prism-ai-lint/plugins` load; the old shared `<Claude config dir>/plugins`
loads with `PLUGIN_DIR_DEPRECATED`; current-directory plugins load only after an interactive `y` (default no) and
never when `CI` or `PRE_COMMIT` is set, with `--format json`, `-q`, or without a terminal, where
`PLUGIN_SKIPPED_UNTRUSTED` reports them. A repository cannot opt itself in: a non-explicit directory that resolves
inside the current directory is treated the same way, symlinked files there are ignored, file names with control
characters are refused without a prompt (they could rewrite it), only the files shown in the prompt are imported,
the old shared directory does not load in CI or pre-commit, and a relative `XDG_CONFIG_HOME` is ignored. The guard still returns before any
plugin loads. Released as a breaking change (CI setups relying on current-directory plugins must pass
`--plugin-dir`). **Why:** a tool that secures agent configuration must not run the code of the repository it
inspects; reproduced by `tests/test_plugin_trust.py` before the fix. **Reverse when:** plugins become declarative
(non-executable) rules, so loading them can no longer run code.

## D-045 · Generated allow rules cover only local, read-only or self-contained commands
`--generate` keeps writing a stack-specific `allow` baseline, but only for commands with no effect outside the working
tree that cannot rewrite history: read-only git, the safe Makefile targets, the language test/lint/format/typecheck
tools and read-only cluster or CI views. `git add`, `git commit`, the Makefile targets that start or stop services
(`up`, `down`, `dev`, `run`, `logs`) and the gated targets (`deploy`, `release`, `publish`, `push`, `promote`,
`rollback`) are generated as `ask`, both bare (`Bash(make up)`) and with arguments (`Bash(make up *)`); the gated list
wins when a target is in both lists. FIXER_POLICY.md now names this baseline as the one exception to "never add an
allow rule". **Why:** `make up` / `make down` were allowed while `docker compose up` / `down` were asked (D-029), and
the policy text said no code path adds an allow rule while `--generate` did; a regenerated fleet PR made both
visible. **Reverse when:** Claude Code gains a per-command "effect" classification that makes the baseline list
unnecessary.

## D-044 · DESIGN.md is an optional, on-demand contract: wired, linked and sized, never judged
A `DESIGN.md` (root or nested) is discovered deterministically — hidden, dependency, build, cache and git-ignored
trees skipped, linked directories not followed, a symlink kept only when it resolves inside the project — and checked
for `@` imports, local Markdown links (`DESIGN_DEAD_LINK`, resolved from the contract's own folder), commands against
its nearest `Makefile` / `package.json`, and an on-demand size budget (`design_warn_lines` 400 /
`design_warn_tokens` 10000, `DESIGN_LONG`). Prism reports four separate facts: present, analysed, referenced by an
instruction file (`DESIGN_UNREFERENCED` when not), and loaded at launch by an `@import` from an always-loaded file
(`DESIGN_ALWAYS_LOADED`). It is not style-linted and no fixer edits it.
**Why:** no agent loads a file because it is called `DESIGN.md`; a contract only works when an instruction file points
to it, and it costs context only when it is read for UI work, so the 200-line target of always-loaded files and the
"write terse bullets" style hints would push design rationale towards compression. Prism stays generic: it requires no
contract, imposes no section schema, brand or organisation policy, and does not certify usability, visual quality or
accessibility — those need a run of the product. **Reverse when:** a documented loader starts reading `DESIGN.md` by
name (then `DESIGN_UNREFERENCED` is wrong), or contracts are routinely imported at launch (then the always-loaded
budget applies).

## D-043 · The AGENTS.md import goes after a leading title
When `CLAUDE.md` does not import `AGENTS.md`, `--fix` adds `@AGENTS.md` as the first line, or right after the
first line when that line is a level-1 heading (`# Title`). Claude Code expands an `@import` wherever it stands,
so the loaded content is the same.
**Why:** markdownlint `MD041` (first line must be a top-level heading) failed the 2026-11 `--align` PRs in
repositories that lint Markdown, on a line the fix had added. **Reverse when:** a documented loader rule requires
the import on the first line.

## D-042 · Repairs keep a sorted JSON file sorted
`Report.edit` passes every `.json` repair through `JsonKeyOrder`: when the on-disk file had its keys sorted (at
least three ordered adjacent pairs, none out of order) and the repaired text was written by `dump_json` but lost
that order, the text is re-emitted with sorted keys. Files with any other order, JSONC and hand-shaped text keep
the repair as written; new files are untouched.
**Why:** a repair appends the keys it adds (exec-form `args`, `$schema`), so in repositories whose pre-commit
sorts JSON keys, every `--fix` and `--align --fix` PR failed its own pre-commit check (seen on the 2026-11
`--align` rollout). **Reverse when:** the writer preserves the original key order and formatting in general.

## D-041 · chrysa shared standards adopted; legacy lint debt grandfathered, not hidden
The shared-standards sync (ruff rule set, pre-commit hooks, Makefile contract, CI workflows) is adopted as is, with
three repo-specific adjustments. The new ruff rules (complexity `C901`/`PLR09xx`, `PLR2004`, `PERF401`) are enforced
on new code; the existing violations carry a `# noqa` written by `ruff check --add-noqa`, so each one stays visible
and can be paid down one function at a time. `python-print-detection` skips `prism_ai_lint/`, `prism-ai-lint.py` and
`examples/`: a CLI writes its report, prompts and warnings with `print` by design. The Makefile declares
`makefile-tier: lib`, drops the forbidden `type-check` alias and adds `dev` and `test-cov`.
**Why:** a ~9000-line procedural engine cannot be refactored to the new thresholds in a sync PR without risking the
guard and permission logic; a blanket per-file ignore would hide new debt too. **Reverse when:** the engine is split
enough that the grandfathered `noqa` comments can be removed.

## D-040 · Codex is a first-class target; `--align` mirrors only what tightens
Codex layers (`$CODEX_HOME` or `~/.codex`, project `.codex/`) are linted like Claude Code ones, against a 2026-11 snapshot
of the Codex docs and `config-schema.json` (`_reference.py`). Codex checks are **report-only**: the stdlib reads TOML but
cannot write it, and a hand-rolled TOML writer would risk corrupting user config. `.rules` files are Starlark: they are read
with `ast.literal_eval`, never executed, and anything non-literal is reported (lint) or blocked (guard). The guard handles
Codex `apply_patch` by rebuilding the edited text; on guarded files a chunk must match exactly once, so the judged text
is the written text. `--align` is opt-in: it adds the parity checks and, with `--fix`, writes only deny/ask mirrors
(`forbidden`/`prompt` rules in a marked `prism-ai-lint.rules`, `Bash()` deny/ask in Claude Code), a `Read()` deny on
`~/.codex/auth.json`, and the canonical guard hook of this installation into a **new** `.codex/hooks.json` (an
existing hook command is never copied, and nothing is written through a symlink). The Codex guard replays `apply_patch`
sections in order like codex-rs and treats any uncertainty on a guarded file as a block; Codex config keys work on an
allowlist, so a key newer than the snapshot cannot loosen anything unnoticed. Copying MCP servers, skills or subagents adds a
capability, and instruction files are critical content, so those stay report-only with the next step. **Why:** owner request
(2026-11-02) for native Claude Code + Codex support and a way to make both enforce the same rules; never-loosen still
holds on both sides. **Reverse:** set `[codex] enabled = false`; drop `--align` to keep the two tools independent.

## D-039 · Published with Trusted Publishing to PyPI and as a Docker Hub image
A release on `main` is built once and published from the same workflow: TestPyPI, then PyPI
through Trusted Publishing (OIDC, no stored token), then the image `docker.io/chrys4/prism-ai-lint`
(`<version>` and `latest`) built from that wheel. **Why:** owner decision (2026-10-28): open-source
tools ship through PyPI and a public Docker Hub image; GHCR stays for internal images. A release
created with `github.token` does not start other workflows, hence one workflow. Licensed
Apache-2.0 and the `ai-lint` aliases of D-028 dropped in v2.0.0, so the published package does not
clash with the unrelated `ai-lint`. **How to apply:** the PyPI and TestPyPI projects trust
`release.yml` with the environments `pypi` and `testpypi`; Docker Hub uses the repository variable
`DOCKERHUB_USERNAME` and secret `DOCKERHUB_TOKEN` (setup and recovery: [docs/RELEASING.md](docs/RELEASING.md)). Supersedes the `PYPI_API_TOKEN` path of D-020
and D-028. **Reverse:** remove the publish jobs; published versions can only be yanked.

## D-038 · Session-link trailers are assistant attribution
A `Claude-Session:` trailer linking the commit to the assistant session that wrote it is attribution, like
`Co-Authored-By`. It is matched in files and history (`ATTR_TRACE` / `ATTR_HISTORY`), the generated commit-msg hook strips
it, and a hook that strips it counts as the guard. **Why:** owner decision (2026-10-25); the link discloses the tool as
surely as a co-author line. **Reverse:** drop the pattern and the hook's `sed` expression.

## D-037 · UserPromptSubmit hooks are checked for JSON input and anchored matching
A hook that reads stdin as text never sees the prompt: Claude Code sends JSON. The prompt-engineering hook then injected its
whole spec on every prompt (even `ok`), and an injection stays in the context for the rest of the session. `APE_*` and
`HOOK_BROAD_MATCH` report this, plus a hook script with no wiring, wiring with no script, and a substring test that fires on
any prompt mentioning a path. **Why:** the cost is silent and compounding. Report only: the fixer never edits a user's hook.
**Reverse:** drop `_APE_HOOK.check_repo`.

## D-036 · Audit, report and force modes; mods, env switches and dead references are reports
`--audit` runs read-only and exits 1 when changes are pending; `--report FILE` writes a Markdown report outside the scanned
repos (with a per-repo table); `--force` regenerates what the tool generates (union for permissions, existing deny/ask rules,
guard hooks, instruction files and `.mcp.json` kept, backups kept) and implies `--full-yes --generate`. New report-only checks:
`MOD_*` (plugin mods), `ENV_*` (weakening or deprecated `env` entries, raised output caps, weaker nested sandbox),
`INSTR_DEAD_REF` and `TOKEN_LISTING_BUDGET`. **Why:** a repo-wide audit must not write, regenerating from scratch must still
never loosen, and a user's own `env` or mod is theirs to change. A dead reference is judged only where the answer is certain
(first directory exists, Makefile without `include`, package with scripts). **Reverse:** drop the flag or the checker call.

## D-035 · Hook fields are validated; gating hooks should fail closed; SessionStart prints git state
New findings `HOOK_FIELD_VALUE` (bad `onFailure`, `asyncRewake`, `continueOnBlock`, `statusMessage`) and
`HOOK_FAIL_OPEN` (info: a PreToolUse/UserPromptSubmit script that blocks via exit 2 or permissionDecision, without
`onFailure: "block"`, lets calls through when it crashes or times out). The installed guard hook now sets
`onFailure: "block"`. `--generate` adds a SessionStart hook (git branch, 15 status lines, 3 commits) so the agent
skips those tool calls. **Why:** fail closed is the project rule, and the docs say failures do not block by default.
Report only: the fixer never edits a user's hook. **Reverse:** `[generate] session_context_hook = false`.

## D-034 · Generated hooks that save tokens and keep memory across compaction
`--generate` adds a PreToolUse `Read` guard (exit 2 above `read_guard_kb`, default 256 KB, only when the read has no
offset/limit) and a PreCompact hook that snapshots git state. **Why:** one whole-file read of a big file costs tens of
thousands of tokens; a compaction otherwise forgets uncommitted work. Both are cost aids, not security controls, so
they fail open on any error. PostToolUse cannot rewrite built-in tool output, so no output-trimming hook is generated.
**Reverse:** `[generate] read_guard_hook = false`, `compact_hook = false`.

## D-033 · Reference follows the docs: settings keys, permission modes, effort scale
Added ~65 documented top-level settings keys, `PERMISSION_MODES` (incl. `auto`, `dontAsk`), and `xhigh`/`max`
in the effort scale. New findings: `PERM_MODE_UNKNOWN` (typo in `defaultMode`, never rewritten) and
`SETTINGS_SKIPS_PROMPT` (`skip*PermissionPrompt`, `skipWebFetchPreflight` set true; reported, never changed).
**Why:** a key unknown to the tool was reported as noise, and `xhigh`/`max` ranked -1 so a high effort floor was
never flagged. Knowing a key never allows it. **Reverse:** drop the keys from `_reference.py` (snapshot 2026-10).

## D-032 · Scaffolded AGENTS.md carries a short working-style section
Five lines (assumptions, smallest change, surgical edits, verifiable check, short replies), only when no
instruction file exists (`[instructions] baseline_guidelines`). **Why:** a short always-loaded
section is cheap and prevents over-building; a long copy of an external guideline file is not
(about 600 tokens in every session). Written in our own words: see
[docs/EXTERNAL_REFERENCES.md](docs/EXTERNAL_REFERENCES.md).

## D-031 · Rule sections never become on-demand skills
`procedure-to-skill` skips a CLAUDE.md section whose title contains a word from
`[restructure] keep_in_instructions` (non-negotiable, must, never, rules, conventions, security...). **Why:** a
"Non-negotiable conventions" section moved to a skill is loaded only when the model decides to read it;
rules must stay always-loaded, procedures may not. A plain word list, not a regex: the policy is untrusted.

## D-030 · Generated settings default to the cheapest model and effort
`--generate` writes `model = "haiku"` and `effortLevel = "low"` into a project's settings when
absent (`[generate] default_model`, `default_effort`; `""` disables). **Why:** the tool ranks work by
tokens saved; a project that never chose gets the cheapest session. An existing value always wins
(`setdefault`), and the policy values are untrusted: only a known alias and a known level are written.

## D-029 · Generated permissions follow the detected stack
`--generate` writes the token-saving deny-reads only for toolchains the project uses (Python caches
only for Python, `node_modules`/`.next`/`dist` only with a package manager). External-action `ask` rules and
`Read(**/.terraform/**)` stay in every project: an `ask` overrides a user-scope allow, and stack detection
can miss a tool (nested manifests, Enterprise remotes). **Why:** the goal is a
configuration as close to the project as possible; rules for absent tools are noise. Rules already
present in a file are never removed by the tool (never loosen). `docker compose up/down` is generated
as `ask`, not `allow`: starting or stopping containers is an action with effect.

## D-028 · Renamed to prism-ai-lint; former names keep working during the transition
Distribution, package, CLI, policy file, cache and pre-commit hook are now `prism-ai-lint` /
`prism_ai_lint` / `.prism-ai-lint.toml` / `~/.cache/prism-ai-lint/`. The version is computed
from the git tag by setuptools-scm instead of being typed. **Why:** the `ai-lint` name on PyPI
belongs to an unrelated project, so `pip install ai-lint` installed someone else's package.
**How to apply:** `.ai-lint.toml` is still read (deprecation warning) and still protected by
the guard; the `ai-lint` command and pre-commit hook id remain as aliases; `--restore` also
looks in `~/.cache/ai-lint/trash`; `.ai-lint/plugins` is still loaded. The release workflow
builds the distribution and publishes to PyPI only when `PYPI_API_TOKEN` exists (it used to
fail on every push to `main`). The GitHub repository rename is a manual step; GitHub Pages
does not redirect the former URL. **Reverse:** drop the aliases once users have migrated.

## D-027 · SonarCloud analysis from CI, with coverage
SonarCloud project `chrysa_agent-config-lint` (organisation `chrysa`). `sonar-project.properties`
configures a CI analysis that also imports `.reports/coverage.xml`; the CI step runs only when
the `SONAR_TOKEN` secret exists, on the Python 3.13 job. Third-party actions are pinned to a
commit SHA. **Why:** automatic analysis cannot import coverage, so the quality gate had no
coverage signal. **How to apply:** turn off automatic analysis in SonarCloud, then add the
`SONAR_TOKEN` secret; until then the step is skipped and automatic analysis keeps running.
`pythonsecurity:S6549` on the guard's path handling stays open pending an explicit decision.
**Reverse:** only if SonarCloud is dropped.

## D-026 · No project-specific names in the core defaults
The core ships generic defaults only. Repository-specific critical documents go in
`[critical] extra_files` of that repository's `.prism-ai-lint.toml`; standards-repository markers go in
`[profile] standards_markers`. This repository lists its own `docs/FIXER_POLICY.md`,
`docs/CONVENTIONS.md` and `docs/CLAUDE_CODE_BEST_PRACTICES.md`, so its guard
protection is unchanged (a test runs the guard against it). **Why:** prism-ai-lint is a standalone,
public tool; hard-coding one ecosystem's file names in every scan was wrong for other users.
**How to apply:** `extra_files` only adds protection; a guarded agent cannot remove entries
(only `[reference]` of `.prism-ai-lint.toml` is editable). Absolute or `..` paths are ignored with a
warning. **Reverse:** never put project names back into the defaults.

## D-025 · [flags] only sets options that never write; two unreliable checkers removed
The `[flags]` table of `.prism-ai-lint.toml` can set reporting and probing options only (`strict`,
`no_cli`, `verbose`, `format`, `details`...). `fix`, `generate`, `interactive`, `full_yes`,
`user`, `approve_conversion`, `plugin_dir` and `policy` are rejected with a warning.
**Why:** that file lives in the scanned repository; honouring `fix = true` or
`approve_conversion = true` would let a repository turn a read-only run into one that writes
files or approves critical content. `account_capabilities` (looked for a model name in
`claude --version`, which prints none; invented token limits) and `project_adaptation`
(project kinds unknown to `ProjectProfiler`, recommended skills that exist nowhere) were
removed instead of wired: they could only produce wrong findings, and `--generate` already
adapts configuration to the detected stack. **Reverse:** reintroduce either only on a
reliable data source, with tests against real output.

## D-024 · The guard must survive how Claude Code launches it
The session hook runs `python …/prism_ai_lint/_engine.py --guard` from the agent's working
directory. The engine puts its package root on `sys.path` when run as a script, and in guard
mode `main()` loads the policy inside a fail-closed `try` and dispatches before any catalogue
or plugin loading. **Why:** a script run could not import `prism_ai_lint` (exit 1, which Claude Code
treats as non-blocking, so every edit went through), a malformed legacy policy file had the
same effect, and loading `.prism-ai-lint/plugins/*.py` there ran repository code before each tool
call. **How to apply:** keep guard mode free of repository-provided code; any new early
failure must return 2. A test launches the guard as the hook does. **Reverse:** never.

## D-023 · The guard protects the whole linter package
`GuardChecker.protected_path` treats every file under the `prism_ai_lint/` package, plus the
`prism-ai-lint.py` wrapper next to it, as "the linter itself". **Why:** it used to protect only
`_engine.py` and `guard_checker.py`, so a guarded agent could edit `content_validation.py`
(disabling human validation), the wrapper, or `_reference.py` (attribution and secret
patterns, known tools). Every extraction out of the engine widened that gap. **How to
apply:** new modules are covered automatically; do not add per-file exceptions. **Reverse:**
never loosen this; if a file must become agent-editable, move it out of the package.

## D-022 · Run state lives in one object, not module globals
Options set by `main()` (verbosity, language, debug log, scaffold, min level...) live in
`prism_ai_lint._runtime.state` (`RunState`), next to the base helpers `log`, `read_text`,
`_loc` and `dedupe`. **Why:** `main()` used to rebind `_engine` module globals, so any
function moved out of `_engine.py` would read stale values; the only way out was
duplicating code, which splits security checks into two diverging copies. One shared
state object lets checks move into thematic modules with a plain import and no cycle.
**How to apply:** read and set options through `state.<name>`; tests patch
`monkeypatch.setattr(m.state, "<name>", value)`. Extracted modules import from
`prism_ai_lint._runtime`, never from `prism_ai_lint._engine`. **Reverse:** only if the engine becomes a
single object that carries its own options.

## D-021 · Configuration files are critical content
Project configuration files (`.prism-ai-lint.toml`, `pyproject.toml`, `.mcp.json`) are
critical content like instruction files and docs. Guarded sessions block unvalidated
edits. **Why:** configuration defines how the project runs; a change without human
review could silently introduce errors (malformed TOML), security gaps (exposed
MCP credentials), or inconsistency. Critical validation gates prevent unattended
rewrites. **How to apply:** `CriticalContentValidator` treats config files the same
as `CLAUDE.md`, `AGENTS.md`, and `.claude/rules/*.md`; guard blocks writes and
prompts for approval. **Reverse:** only if configuration becomes auto-generated
from a trusted schema with validation, making human review redundant.

## D-020 · PyPI publication for wider adoption
prism-ai-lint is published to PyPI (`pip install prism-ai-lint`) alongside git-clone installs.
The wheel includes the full engine package and CLI entry point, built from
`pyproject.toml` as the single source of truth. **Why:** clone-and-run works for
development, but users want package-manager install for CI/CD, reproducible
environments and version pinning. PyPI publication removes friction for adoption.
**How to apply:** `pyproject.toml` declares project metadata, setuptools config and
the console script entry point; CI release workflow builds and publishes the wheel
(requires `PYPI_API_TOKEN` secret). **Reverse:** only if distribution constraints
or licensing change; until then, both install paths (git clone and pip) coexist.

## D-019 · Critical content changes require human validation
Guarded sessions block edits to critical content files: repo contracts (`CLAUDE.md`,
`AGENTS.md`), public/project docs (`README.md`, `ARCHITECTURE.md`, `DECISIONS.md`,
`TESTING.md`), policy/config files and `.claude/rules/*.md`, plus the repository-specific
files listed in `[critical] extra_files` (D-026).
**Why:** these files change project meaning, operating rules or standards; an agent may draft
the change, but a human must validate the content before it lands. **How to apply:** the
`--guard` PreToolUse check returns a block reason for changed critical content. Config
hardening checks still run separately. **Reverse:** only if a future approval channel can pass
an explicit validated decision into the guard.

## D-018 · New domains move into object-oriented modules
prism-ai-lint is being decomposed gradually: new isolated domains should live outside
`prism_ai_lint/_engine.py` as thematic modules with small objects and explicit methods. Package
`__init__.py` files stay empty. Current extracted domains are `prism_ai_lint/self_update.py`,
`prism_ai_lint/project_profile.py` and `prism_ai_lint/content_validation.py`. **Why:** a full one-shot
rewrite of the dense engine would be high-risk, but adding new behaviour to the monolith keeps
increasing coupling. Object modules let tests target one domain without importing unrelated
engine state. **How to apply:** extract one domain at a time, keep public CLI behaviour
stable, and update tests/docs in the same change. **Reverse:** only if packaging constraints
force a single-file distribution again.

## D-017 · Clone installs get an interactive release-branch update prompt
prism-ai-lint checks for a newer fast-forward commit on the release branch (`origin/main` by
default) during interactive text runs from a clean clone, then asks before running
`git pull --ff-only`. The check is cached daily and is silent in CI, JSON output, quiet
mode, pipes and non-interactive sessions. **Why:** prism-ai-lint is often used as a clone-and-run
tool; users should learn that a released update exists without the tool mutating itself or
breaking offline use. **How to apply:** keep update checks best-effort and opt-out
(`--no-update-check`, `AI_LINT_UPDATE_CHECK=0`); never pull without confirmation; only use
fast-forward pulls from the release branch. **Reverse:** if prism-ai-lint becomes package-manager
first, replace the git prompt with package-manager upgrade instructions.

## D-016 · Reports explain adaptation and next actions
prism-ai-lint's human feedback must show not only findings, but the reasoning needed to act on them:
the detected project profile, evidence, why a rule applies, whether it is auto-fixable,
interactive-only or manual-only, and the next command or decision. Standards that are skipped
or downgraded because of the scanned project's profile are reported as such. **Why:** profile
adaptation without explanation looks like inconsistency; a report that only lists problems keeps
the human in the verification loop. Clear feedback lets prism-ai-lint be trusted in CI, interactive
review and unattended guard workflows. **Reverse:** none foreseen; output may become more compact,
but it must keep the profile/evidence/action split.

## D-015 · Scanned-project profile drives generated config
prism-ai-lint adapts to the project it scans before generating or judging Claude configuration.
The project profile — CLI, library, full-stack app, frontend, infrastructure, standards repo,
game/tooling repo, config-only repo; plus detected stack, runtime, maturity and local policy —
decides which checks are errors, warnings or hints and which artifacts are generated. **Why:**
the same Claude Code best practice or shared-standard rule can be correct for one repository
and noise for another. Blindly applying every known rule would create false positives, bloated
context and unsafe generation. **How to apply:** detect first, generate second; prefer no-op or
info-level guidance when intent is unclear; ask interactively when the choice changes behaviour;
never use adaptation to loosen config automatically.

## D-014 · Conventions are written down in this repository
The conventions prism-ai-lint follows for itself (repo legibility, Python tooling, CI/CD, documentation,
security and agent legibility) live in [docs/CONVENTIONS.md](docs/CONVENTIONS.md), and the actionable
subset is translated into [.claude/rules/conventions.md](.claude/rules/conventions.md).
**Why:** a public tool must not depend on a document that lives outside it; a short, local file keeps
context small while making the deliberate exceptions explicit: root `prism_ai_lint/` package while
prism-ai-lint is repo-local (D-011), zero runtime dependencies over container-first runtime, and gradual
engine decomposition. **Reverse:** if the conventions grow, split them by topic rather than copying an
external corpus.

## D-013 · Claude Code best practices are mapped, not copied
The official Claude Code best-practice guidance is captured as a compact prism-ai-lint mapping in
[docs/CLAUDE_CODE_BEST_PRACTICES.md](docs/CLAUDE_CODE_BEST_PRACTICES.md), while
[CLAUDE.md](CLAUDE.md) keeps only the always-needed operational rules. **Why:** the source
document is a workflow guide, not a repo-local instruction file; copying it into
always-loaded context would fight prism-ai-lint's own token-cost goals. The project should
translate those practices into checks, generation defaults, restructuring suggestions and
maintenance rules: executable verification, concise `CLAUDE.md`, scoped permissions,
bounded MCP, on-demand skills, focused subagents, aggressive context management and
independent review. **Reverse:** only if the official guidance becomes directly consumable
as a short machine-readable policy; until then, keep the mapping curated and dated.

## D-012 · Computed version + release-on-main (git-cliff)
The version is **computed, never typed** : `VERSION` is
derived at runtime from package metadata, else `git describe`, else a dev
placeholder. A push to `main` runs the Release workflow: git-cliff computes the
next semver from the Conventional Commits since the last tag (`--bumped-version`),
builds the notes, and the commit is tagged `vX.Y.Z` with a matching GitHub release
(one commit on main = one release, CI-048). It no-ops when nothing new landed.
**Why:** hand-typed version strings drift and conflict on merge; the commit graph
is the single source of truth. git-cliff alone (no GitVersion/.NET) keeps the
release job simple and works from zero tags. **How to apply:** never edit a
version by hand; land Conventional Commits and let main cut the release.
`cliff.toml` configures git-cliff.

## D-011 · Engine as a package with an empty `__init__` (not `src/`)
The engine is a package `prism_ai_lint/` (`_engine.py` for now), with an **empty
`__init__.py`**; callers import `prism_ai_lint._engine`. **Why:** the package layout
satisfies "code split into modules" and lets `_engine` be broken into finer
modules later (issue #3) without changing the import surface. `src/` layout is a
common rule for **distributed libraries** with a public API; prism-ai-lint is
a repo-local CLI (D-003) run from a clone, so a **root package** keeps
`import prism_ai_lint._engine` working with no install and no `sys.path` hacks. The
empty `__init__` follows the request/standard to keep package inits free of
logic. **Reverse:** if published as an installable library, move to `src/` and add
a public API in `__init__`. Other common practices are met: all tool config
in `pyproject.toml` `[tool.*]`, Conventional Commits, invariant local `make` shortcuts,
CI wired directly to the tools, Ruff line-length 120, caches git-ignored.

## D-010 · Renamed `claude-lint` → `prism-ai-lint`
The tool checks configs for several agent tools, not just Claude Code. **Why:** the name
implied Claude-only and misled. **Reverse:** would only make sense if multi-tool support
were dropped. Legacy policy filenames (`.claude-lint.toml`) stay accepted for back-compat.

## D-009 · Multi-tool, not Claude-only
Recognise `.github/copilot-instructions.md`, `.cursorrules`, `.windsurfrules`, `GEMINI.md`
as always-loaded instruction files; Codex/ChatGPT read `AGENTS.md` directly. **Why:** the
same token/attribution/size problems apply to every agent's instruction file. Claude Code
remains the deepest-supported target (settings, hooks, MCP, skills…).

## D-008 · Security files are scaffolded, secrets/hooks are not auto-fixed
`--generate`/`-i` can create a missing `PreCompact` hook and a secrets `.gitignore` block.
But a committed API key is never auto-removed and a project-specific missing hook is not
invented. **Why:** offering a safe, generic file helps; editing secrets or guessing
project logic is unsafe. Writes stay inside the scanned repo or the user config dir.

## D-007 · Model / effort / scopes are policy-configurable
`TOKEN_MODEL`/`TOKEN_SUBAGENT_MODEL`/`TOKEN_EFFORT` read `[tokens]` (preferred_model,
heavy_models, subagent_model, max_effort) instead of hard-coding names; `[scopes]` sets the
expected scope per item type. **Why:** teams differ; hard-coded "Opus is heavy" ages badly.

## D-006 · Verbose change reporting via a module-level `CHANGE_LOG`
`-v` summarises each changed file; `--diff` prints the unified diff. **Why:** "fixed 6
items" hides what actually changed. A `--fix` pass re-scans with a fresh `Report`, so the
change record must outlive the report — hence a module-level accumulator, reset per run.

## D-005 · `--fix` runs re-scan passes (max 5), only tightening
Apply → re-scan → repeat until stable. **Why:** one fix can unlock another (e.g. moving
`mcpServers` out of settings). Bounded at 5 to avoid loops. The invariant holds every pass:
see [docs/FIXER_POLICY.md](docs/FIXER_POLICY.md).

## D-004 · Engine + CLI split (`prism_ai_lint.py` + `prism-ai-lint.py`)
The logic lives in an importable module; the hyphenated CLI is a thin wrapper. **Why:** a
hyphenated filename is not importable, so mypy/coverage/tests could not attach to it.
**Reverse:** none foreseen; the split is invisible to users.

## D-003 · Standard library only; PyYAML optional
No runtime dependency. PyYAML gates only the editable catalogue and degrades gracefully.
**Why:** the tool must run anywhere with a bare Python ≥ 3.13 (never lower), including CI, with no install
step. A new dependency needs a strong, documented justification.

## D-002 · Faithful to a dated docs snapshot; unknown ≠ error
Reference data (keys, events, tools, fields) mirrors the official docs at a noted date;
unknown keys are reported as info, never errors, and the catalogue can extend the sets.
**Why:** the docs move; the tool must not hard-fail on config newer than its snapshot.

## D-001 · Never loosen; guard fails closed
The founding invariant: automatic actions only tighten/repair; the guard blocks on any
loosening or ambiguity. **Why:** a config linter that can widen permissions is a liability.
This is non-negotiable — see [docs/FIXER_POLICY.md](docs/FIXER_POLICY.md) and
[CLAUDE.md](CLAUDE.md).

## Open questions
- Publication (PyPI package / GitHub Action / Docker image) vs repo-local: currently
  repo-local (clone + run; `make docker-test` only for CI). Revisit if external adoption grows.
- Cursor `.cursor/rules/*.mdc` frontmatter and size are checked (`CURSOR_*`); whether the
  other Cursor files need checks is open.
- The `permission-rules` group was last compared with its page on 2026-10-11. Read that page again before treating
  `HEADLESS_NO_PERMISSION_MODE` or `Task(Name)` rules as more than a hint.
