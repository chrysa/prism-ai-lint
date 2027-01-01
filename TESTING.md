# Testing

How this repo is tested and what "green" means. Structure: [ARCHITECTURE.md](ARCHITECTURE.md).

## Run

- `make test` — the pytest suite (`tests/`, ~30 files).
- `make check` — lint + typecheck + test; the gate before declaring work done.
- `make cov` — tests with coverage, floor 85% (target 90%).
- `make selfcheck` — runs prism-ai-lint on its own repo (see below).
- `make docker-test` — the suite in `python:3.14-slim`, the CI entry point.

No global install: everything runs through `make`, invoking `python3 -m ruff/pytest/mypy`.

## How the tests work

- The engine is imported directly (`import prism_ai_lint`) via the `linter_module` fixture — most
  unit tests call functions (`check_*`, `scaffold_*`, `guard_check`, `load_policy`) and
  assert on the resulting `Report.findings` / `new_files` / `edits`.
- Integration tests use the `env` fixture: a miniature HOME + `a custom config dir` + sample
  repos, and `env.run(*args)` which invokes the **CLI as a subprocess** with `HOME` /
  `CLAUDE_CONFIG_DIR` overridden, so end-to-end output and exit codes are covered.
- Coverage measures the subprocess too: when `COVERAGE_RUN` is set, `env.run` launches the
  CLI through `coverage run --parallel-mode`, and `make cov` runs `coverage combine`.
- Globally-installed pytest plugins that assume a Django app are disabled in
  `addopts` (`-p no:django` etc.). Some projects need extra `-p no:<plugin>` flags.

## `make selfcheck` semantics

`tests/_selfcheck.py` runs prism-ai-lint on this repo and **fails only on a real in-repo
attribution trace or leaked secret** (`ATTR_TRACE`, `API_KEY_LEAK`, `SECRET_INLINE`).
Advisory findings (a missing hook, unscoped rules, long descriptions) do **not** fail it.
Expected terminal line: `traces in repo: 0`.

## What every change must add

- A bug fix or new check ships with a test that fails before the fix / without the check.
- A new fixer needs a test asserting it does **not** loosen config or write outside the
  scanned repo / user config dir (the invariant in [docs/FIXER_POLICY.md](docs/FIXER_POLICY.md)).
- False-positive fixes get a regression test (a case that must NOT be flagged).

## Conventions

- Tests are unannotated (mypy checks `prism_ai_lint.py` / `prism-ai-lint.py`, not `tests/`).
- Keep fixtures minimal and hermetic; never touch the developer's real `~/.claude*`.
- Do not lower the coverage floor to make a change pass.

## Quality floors

| Gate | Floor | Where | How to raise it |
| ---- | ----- | ----- | --------------- |
| Coverage, whole package | 85% | `ci.yml`, `make cov` | add tests, then raise `--fail-under` in both places |
| Coverage, mutation paths (guard, critical content, permission rules, secret scans, write scope, apply) | 90% | `ci.yml` | same; add a module to the list when it can write or loosen, never remove one |
| mypy codes | `no-any-return`, `attr-defined`, `index`, `arg-type`, `assignment` enforced | `pyproject.toml` | remove a code from `disable_error_code`; never add one |
| `noqa` comments in the package | `BUDGET` | `tests/test_noqa_budget.py` | split the function, then lower `BUDGET`; the test fails in both directions |

The `install` CI job builds the wheel, installs it, scans a sample project with the package index disabled, and
installs from git, on Linux and Windows with Python 3.13 and 3.14.

## Report-only checkers

`tests/test_mod_checker.py`, `test_env_checker.py`, `test_permission_rules_checker.py`, `test_other_tools_checker.py`, `test_surfaces_checker.py`, `test_claude_files_checker.py` and `test_hook_interpreter_scripts.py` build a
small tree in `tmp_path`, run one checker and compare the `(level, code)` set; a clean tree must report nothing. `test_audit_mode.py`
covers `--audit`, `--report` and `--force` end to end (read-only, report outside the repo, deny rules kept).
`test_codex_checker.py` does the same for Codex layers, `test_codex_parsers.py` covers the `.rules` and `apply_patch`
parsers (unreadable input must raise), `test_codex_align.py` checks that `--align --fix` only tightens and is stable after
one pass, and `test_guard_codex.py` checks every Codex loosening is blocked and tightening allowed. `conftest.py` points
`CODEX_HOME` at an absent folder for every test, so the developer's `~/.codex` is never read.

## Hostile-input matrix (SEC-01..10)

The scenarios of [reports/specs/security-test-matrix.md](reports/specs/security-test-matrix.md). The `sec_box`
fixture (`conftest.py`) isolates `HOME`, the Claude Code config dir and the Codex home, and gives a folder outside
every scanned scope. "Red on base" means the test failed on `dcda47a` and the same change fixes it.

| Id | Scenario | Tests | Status |
| -- | -------- | ----- | ------ |
| SEC-01 | traversal, symlinks, absolute paths: no write outside the scope | `test_sec_01_write_scope.py`, `test_repository_confinement.py`, `test_scan_policies.py`, `test_scaffold_security.py`, `test_readonly.py`, `test_review_safety.py`, `test_conversion_apply.py` | covered; bug fixed (writes followed a symlink out of the repo; red on base); `-i` proposals, moves, parking, trash and the TUI writer are gated too (moves, and a link of a repository into the user's config dir: red on `00a9055`); a repair of a repository lands in that repository only, whatever its marketplace, hooks or git config name, and its policy decides about that repository only (red on `2457ec3`); `--apply-conversion` refuses a linked target |
| SEC-02 | file changed between scan and apply | `test_sec_02_03_apply_integrity.py` | covered; bug fixed (the newer content was overwritten, and an unreadable file was taken as empty; red on base) |
| SEC-03 | write error mid-apply (`ENOSPC`) | `test_sec_02_03_apply_integrity.py`, `test_whole_file.py`, `test_restore.py`, `test_review_undo.py` | covered: failure reported, backup of every target taken before the first write; bugs fixed (a full disk left a cut file, a second undo removed what the first one had given back; red on `0d976b4`) |
| SEC-04 | `--fix` twice changes nothing | `test_sec_04_idempotence.py` | covered (with and without `--generate`) |
| SEC-05 | hostile plugin | `test_plugin_trust.py`, `test_plugins.py` | covered for load/raise/consent and "guard never imports plugins"; a trusted plugin that loops or mutates the report is not bounded (plugins are trusted code once opted in, D-046) |
| SEC-06 | guard as a real process, malformed input | `test_sec_06_guard_process.py`, `test_guard.py` | covered; bug fixed (a non-object JSON payload was allowed; red on base) |
| SEC-07 | secrets never in outputs; backups not world-readable | `test_sec_07_secret_exposure.py`, `test_secret_scan.py` | covered; bug fixed (backup dirs were 0755; red on base) |
| SEC-08 | pathological inputs | `test_sec_08_pathological_inputs.py`, `test_untrusted_input_hardening.py`, `test_scan_resilience.py`, `test_sec_08_malformed_shapes.py`, `test_scan_policies.py`, `test_scan_git.py`, `test_terminal_text.py` | covered; bugs fixed (a program named in the git settings of a repository ran during a scan, a name with a line break added lines to the report, a settings key of the wrong JSON type, a malformed URL in a rule, deep JSON nesting, an integer over the int-string limit and an invalid settings file next to the APE hook crashed the scan; red on base) |
| SEC-09 | conversion / `--align` never widens | `test_sec_09_align_never_loosens.py`, `test_codex_align.py`, `test_guard_codex.py`, `test_agent_conversion.py` | covered: guard `settings_violations` oracle plus per-command Codex decision ordering |
| SEC-10 | path forms classified alike | `test_sec_10_path_forms.py` | POSIX forms covered; drive letter / backslash / UNC forms skipped off Windows (no Windows runner in CI) |
