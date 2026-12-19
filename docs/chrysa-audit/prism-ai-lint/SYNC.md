# SYNC — prism-ai-lint mission (CHRYSA v1.1 pack, mandate V1.16)

- **State:** PARTIAL (candidate ready for review; owner-held gates open, see Blockers).
- **Run:** `prism-ai-lint-v1.1-20261219-r1`, first run of this mission on this branch; no earlier run state,
  checkpoint or export found in the pack or the repository (RUN-STATE.md not provided).
- **Base:** `origin/develop` dcda47a (frozen base of the launch). **Branch:** `chrysa-herdr/v1.1/prism-ai-lint`,
  local commits only, nothing pushed. Exact head and artefact hashes: `manifest.json`.
- **Revision log:** r1 2026-12-19 lots 0-8.

## Lots

| Lot | Content | Commit | Status |
| --- | ------- | ------ | ------ |
| 0 | Recon: mandate read, repo/PR/CI/release state, baseline 1135 passed | - | done |
| 1 | SEC-01..10 hostile-input matrix; 5 defects fixed (scope gate, stale write, guard fail-open, backup mode, JSON crashes) | 376ab7e | done |
| 1b | LICENSE Apache-2.0 text restored (+ consistency test) | 48e490a | done, owner validation (QST-PRISM-01) |
| 2 | Packaging: wheel/sdist, clean venv, image non-root, pip removed, SBOM, scans | a1cb13f | partial: base OS CVEs (QST-PRISM-03) |
| 3 | Tool registry `--list-tools` (adapter capability matrix) | 74233d2 | done, review |
| 4 | Audit/PVIZ candidate export (this folder) | this commit | BLOCKED_IMPORT |
| 5 | `-i`/TUI writes gated by the same scope | d4b4707 | done |
| 6 | Independent security review: 2 medium fixed | 56a94ba | done |
| 8 | Base image digest bump: 0 fixable CVE left | see findings | done |
| 7 | Review lows: TUI stale check + lost-update fix (F-017), exclusive file creation (F-018 mitigated) | see findings | done |

## Sources and coverage (observed 2026-12-19)

| Source | Status |
| ------ | ------ |
| Mission brief (local pack prompt, 170 lines) | read in full |
| Repository docs, ADR/DECISIONS, CI, specs, roadmap | read (targeted) |
| GitHub PRs / runs / releases (gh, read-only) | collected |
| herdr-cockpit#91 (ACTION-032) | collected: open, no Prism mention -> CONFLICT-PRISM-01 |
| `decisions/convergence.json`, `source-deltas/prism-ai-lint.jsonl`, `repo-sync/review-queue.md`, `multi-llm/`, `RUN-STATE.md` | not_collected (absent from the pack) |
| Notion fiche 527/549, campaign register, Shortcut, Discord, Sonar dashboard, transcript 15/12 | not_collected (not opened by this run) |
| `audit-export/1` schema | not published (pack `priority-pviz-progress.json`) -> candidate format |

## Blockers and next actions

1. Owner: QST-PRISM-01 license, QST-PRISM-02 dotfiles symlink policy, QST-PRISM-03 base image bump (`decisions.md`).
2. Owner: release prerequisites O1/O2 (PyPI/TestPyPI publishers, `DOCKERHUB_TOKEN`).
3. Owner: push the branch and open a PR to `develop` (not done: external action).
4. Campaign: publish `audit-export/1` or acknowledge this candidate; resolve CONFLICT-PRISM-01 (ACTION-032).
5. Next technical lot when authorised: per-plugin timeout proposal (SEC-05), Windows run of SEC-10.

## Coherence report (reception check)

`check_export.py`: PASS on this export (0 cycle, 0 orphan evidence, consumer -> provider orientation on all 10
relations; 5 observed, 3 declared (1 from Notion, 2 from the release workflow), 2 proposed). Reverse impact: shared-standards
change -> prism-ai-lint impacted (F-006); prism-ai-lint change -> ai-config (declared) and chrysa-portfolio-viz
(proposed) marked `stale` until their contract tests run against `--format json` v1 and `--list-tools` v1.

## Handoff

`required_receipt: true`; `schema_id: chrysa-mission-export/candidate-1` (maps to `audit-export/1`);
classification `public` (no secret, no personal data, no private path). Integrity: `manifest.json` lists every
file with its SHA-256; idempotency key `run_id + path + sha256`; append-only: a later run adds `r2`, never
rewrites `r1` rows.
