# Security review — prism-ai-lint mission, lots 1-7

Scope: the CLI (`--audit`, `--fix`, `--align`, `--guard`, `--list-tools`), the wheel and the release image.
References: OWASP ASVS 5.0 (V5 file handling, V12 files and resources, V14 config), OWASP LLM Top 10 (LLM06
excessive agency: the guard), NIST SSDF (PW.7 review, PW.8 testing, PS.3 provenance). Tools run locally:
gitleaks 382 commits (0 leaks), trivy fs (0 vuln/secret/misconfig), trivy image, CycloneDX SBOMs (trivy).
No dynamic test outside `tmp_path` sandboxes; no network service is exposed (one-shot CLI).

## Threat model and trust boundaries

- Untrusted input: every scanned file (repository content, user config), hook payloads on stdin (`--guard`),
  plugin files outside the trusted directories.
- Trusted: the engine, policy TOML given by the user, plugins the user opted into (D-046).
- Assets: the user's agent configuration (must never be loosened), secrets found in it, files outside the scope.

## Findings (severity, evidence, outcome)

| Id | Domain | Severity | Evidence | Outcome |
| -- | ------ | -------- | -------- | ------- |
| PRISM-F-001 | files: write outside scope via symlink (ASVS V12) | high | 376ab7e `tests/test_sec_01_write_scope.py` (red on base) | fixed: scope gate in `apply()` |
| PRISM-F-002 | files: TOCTOU overwrite | medium | 376ab7e `tests/test_sec_02_03_apply_integrity.py` | fixed: stale check |
| PRISM-F-003 | AI agency: guard fail-open on non-object payload | high | 376ab7e `tests/test_sec_06_guard_process.py` (red on base) | fixed: blocks |
| PRISM-F-004 | data: backups world-readable | medium | 376ab7e `tests/test_sec_07_secret_exposure.py` (red on base) | fixed: 0700 |
| PRISM-F-005 | resilience: crash on hostile JSON | medium | 376ab7e `tests/test_sec_08_pathological_inputs.py` (red on base) | fixed |
| PRISM-F-006 | supply chain: license text contradicts metadata | high (legal) | 48e490a `tests/test_license_consistency.py` | fixed locally, owner validation |
| PRISM-F-007 | dependencies: pip vendored CVEs in image | high | a1cb13f trivy lang-pkgs 5 -> 0 | fixed |
| PRISM-F-008 | infrastructure: base image OS CVEs | high | trivy: 65 HIGH (14 fixable) -> after digest bump 51 HIGH, 0 CRITICAL, 0 fixable | mitigated; residual needs owner risk acceptance (image lot only) |
| PRISM-F-015 | files: unreadable file taken as empty by the stale check | medium | 56a94ba (independent review) | fixed |
| PRISM-F-016 | resilience: oversized JSON integer crash | medium | 56a94ba (independent review) | fixed |
| PRISM-F-017 | files: TUI writes without stale check (lost update of settings.json) | low | lot 7 commit, `tests/test_sec_02_03_apply_integrity.py` | fixed |
| PRISM-F-018 | files: check-then-write race | low | lot 7 commit | mitigated: new files O_EXCL+O_NOFOLLOW; edit/move window accepted (needs a concurrent local attacker) |
| PRISM-F-011 | integrations: trusted plugin unbounded | low | TESTING.md SEC-05 | accepted by design (D-046), proposal |
| PRISM-F-013 | files: `-i`/TUI writes bypassed the scope gate | medium | d4b4707 `tests/test_sec_01_write_scope.py` | fixed: `ensure_in_scope` |

## Domains not applicable

Authentication, sessions, per-user authorization, CSRF/XSS, API rate limits: no server, no user account, no
network listener. Secrets: none handled; the tool reads none from the environment and writes `env:VAR`
references only. CI/CD: no workflow changed in these lots (Actions quota exhausted; checks run locally).

## Negative tests

SEC-01..10 matrix (TESTING.md): 47 tests under `tests/test_sec_*.py`, 2 skipped off Windows with a reason.
