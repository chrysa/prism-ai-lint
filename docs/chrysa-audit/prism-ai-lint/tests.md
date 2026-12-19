# Test and verification results — prism-ai-lint mission

All commands run locally from the repository root (Linux, CPython 3.14 via uv; no GitHub Actions run: quota
exhausted). Remote CI results are listed separately and were not triggered by this mission.

## Local gates

| Command | Base dcda47a | Candidate (see manifest commit) |
| ------- | ------------ | ------------------------------- |
| `uv sync --locked --extra dev` | ok | ok |
| `make lint` (ruff check + format --check) | passed | passed |
| `make typecheck` (mypy) | passed, 73 files | passed, 75 files |
| `uv run --locked python -m pytest -q` | 1135 passed | 1190 passed, 2 skipped |
| `make cov` (coverage incl. CLI subprocesses, CI floor 60%) | not run | 84% total (lot 1) |
| `make selfcheck` | traces in repo: 0 | traces in repo: 0 |
| pre-commit hooks on each commit | n/a | passed (neutrality check) |

Skipped (2): `tests/test_sec_10_path_forms.py::test_windows_managed_settings_forms_are_protected` — reason
"drive letters, backslashes and UNC paths resolve only on Windows". Status: skipped, justified (no Windows host).

## Red-first evidence (new tests run against the base code)

New `tests/test_sec_*.py` copied onto a detached worktree of dcda47a: 13 failed, 16 passed. Failures that prove a
defect: SEC-01 symlink write, SEC-02 stale overwrite, SEC-06 `[]`/`null`/`"Edit"`/`42` payloads allowed,
SEC-07 backup mode, SEC-08 deep nesting crash and APE-hook crash. Three white-box failures there are only the
new `apply(..., roots=)` signature.

## Packaging (lot 2)

| Check | Result |
| ----- | ------ |
| `uv build` | wheel + sdist built (version 2.7.3.devN on develop: release tags sit on main) |
| wheel content | `dist-info/licenses/LICENSE` (Apache-2.0 text) and `NOTICE`; `License-Expression: Apache-2.0`; no runtime `Requires-Dist` |
| clean venv (py3.13) install of the wheel | `prism-ai-lint --version` ok |
| `docker build` (local, not pushed) | ok; `id` -> uid=10001(lint); `--version` ok; `--audit --format json` ok |
| trivy image, HIGH/CRITICAL | before: OS 65 + Python 5; after a1cb13f: OS 65 (14 fixable), Python 0; after the base digest bump: OS 51 (0 CRITICAL, 0 fixable), Python 0 |
| trivy fs (vuln, secret, misconfig) | 0 |
| gitleaks (382 commits, redacted) | 0 leaks |
| SBOM CycloneDX (trivy) | image 108 components, source 50 components (kept outside the repo) |
| hadolint | not installed: not run (skipped, tool unavailable) |
| semgrep / bandit | not run (bandit not installed; semgrep would download rules: deferred) |

## Remote CI (observed, read-only)

- PR #169 develop->main at dcda47a: tests py3.13/py3.14, pre-commit, Sonar pass; `shortcut-link` and
  `guardrails/scan` fail (pre-existing).
- release.yml, last 3 runs (2026-11-08..13): build ok, publish-testpypi failure, publish-pypi and docker skipped.

## Reproduce

```sh
uv sync --locked --extra dev
make lint typecheck && uv run --locked python -m pytest -q && make selfcheck
uv run --locked python -m pytest -q tests/test_sec_*.py tests/test_tool_registry.py
uv build --out-dir "$TMPDIR/dist"
```

## Reception check of this export

`python3 docs/chrysa-audit/prism-ai-lint/check_export.py` (read-only): hashes, JSONL, relation fields,
orientation, self-loops, duplicate ids, cycles, git evidence commits.

- On the emitted export: `artefacts 8, findings 14, relations 10, cycles 0` -> PASS.
- On a tampered copy (one doc edited, a reverse edge added, a fake evidence commit): 4 failures reported
  (2 hash mismatches, 1 cycle, 1 missing commit) -> exit 1. The check fails closed.
