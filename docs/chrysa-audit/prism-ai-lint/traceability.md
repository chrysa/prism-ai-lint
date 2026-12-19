# Traceability — mission DoD -> source -> decision -> lot -> evidence

Denominator: the 14 DoD items of the mission brief (milestones 1-4) below. The campaign-wide requirement
register was not collected, so no campaign percentage is given. Status uses: covered (current evidence),
partial, blocked, not started.

| Id | Requirement (mission brief) | Decision | Lot | Evidence | Status |
| -- | --------------------------- | -------- | --- | -------- | ------ |
| M1.1 | `--audit` writes nothing, stable JSON | accepted (existing) | 0 | `tests/test_audit_mode.py`, `tests/test_json_output_doc.py`, `docs/json-output.md` (feedback_schema_version 1) | covered |
| M1.2 | invalid / unknown files handled | accepted | 1 | `tests/test_sec_08_pathological_inputs.py` (2 crashes fixed) | covered |
| M1.3 | `--fix` minimal, backups, rollback | accepted | 1 | `tests/test_sec_02_03_apply_integrity.py`, `tests/test_restore.py` | covered |
| M1.4 | `--fix` idempotent | accepted | 1 | `tests/test_sec_04_idempotence.py` | covered |
| M1.5 | `--fix` scope strict, symlink / traversal | accepted | 1 | `tests/test_sec_01_write_scope.py`, `tests/test_sec_10_path_forms.py` | partial: Windows path forms untested (PRISM-F-012); `-i` writes gated since d4b4707 |
| M1.6 | `--align` never loosens deny/ask | accepted | 1 | `tests/test_sec_09_align_never_loosens.py` (guard oracle + Codex decision order) | covered |
| M1.7 | `--guard` fails closed, hides nothing | accepted | 1 | `tests/test_sec_06_guard_process.py`, `tests/test_guard.py` | covered |
| M1.8 | no secret in reports | accepted | 1 | `tests/test_sec_07_secret_exposure.py` | covered |
| M2.1 | adapter registry, capability per tool | proposed (D-052) | 3 | `--list-tools`, `tests/test_tool_registry.py`, `docs/tool-registry.md` | covered (pending review) |
| M2.2 | token metrics: estimated vs measured | accepted (existing D-050) | 0 | `--usage`, `tests/test_usage_report.py` | covered (no savings claimed) |
| M3.1 | wheel / sdist, clean venv, CLI | accepted | 2 | `tests.md` packaging section | covered |
| M3.2 | Docker non-root, SBOM, licenses | accepted | 2 | `tests/test_dockerfile_contract.py`, trivy SBOMs, `tests/test_license_consistency.py` | partial: 51 unfixed-upstream OS CVEs need owner risk acceptance (PRISM-F-008), license owner validation |
| M3.3 | TestPyPI / PyPI OIDC prepared, published after validation | owner-held | - | release.yml Trusted Publishing; last 3 runs fail at publish-testpypi | blocked (owner O1/O2) |
| M4.1 | pilot on fixtures and this repo only; no fleet rollout | accepted | 1-3 | `make selfcheck` (traces 0); no other repository written | covered |

Counts on this denominator (unique ids): covered 11 (M2.1 pending owner review), partial 2, blocked 1,
not started 0. Progress = 11 / 14 covered by current evidence (same revision, see the manifest commit).
