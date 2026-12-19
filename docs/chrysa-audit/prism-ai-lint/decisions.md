# Decisions and questions — prism-ai-lint mission

Repository decisions taken in these lots (recorded in `DECISIONS.md`, reviewable in the diff):

- D-051: `--fix` writes are scope-gated (repos, Claude Code config dir, Codex home) and refused on stale files;
  backups 0700; non-object guard payloads block; hostile JSON nesting reads as invalid. Status: proposed in the
  local branch, pending owner review.
- D-052: static tool registry (`--list-tools`, `tool_registry_schema_version` 1). Status: proposed.

Owner decisions needed (no decision is assumed):

1. QST-PRISM-01 — License. Restore Apache-2.0 text (commit 48e490a, matches #93 and all metadata) or go MIT
   (then pyproject, NOTICE, README, image label change). Recommendation: keep 48e490a. Impact: wheels currently
   built from develop ship contradictory license files. Also: shared-standards sync must stop overwriting LICENSE
   (provider-side change, not done here).
2. QST-PRISM-02 — Dotfiles users. With D-051, a `~/.claude/settings.json` symlinked into a dotfiles repo is no
   longer repaired (reported `WRITE_FAILED`). Options: keep fail-closed (recommended), or add an explicit
   `[fix] extra_write_roots` policy key. Impact: none on the fleet until a rollout is approved.
3. QST-PRISM-03 — Release image base. Digest bumped locally (all 14 fixable OS CVEs fixed). 51 HIGH, 0
   CRITICAL remain with no upstream fix, in OS packages the CLI does not call. Options: accept the residual
   risk for the image (recommended, re-scan each release) or hold the image until Debian ships fixes.
4. Owner actions already listed in `docs/plans/roadmap-v1.md` Track O and still open: O1 (PyPI/TestPyPI pending
   publishers), O2 (`DOCKERHUB_TOKEN`), O3 (delete unused `PYPI_API_TOKEN`).
5. ACTION-032 (campaign register: "release Prism / herdr-cockpit#91"). Observed 2026-12-19: herdr-cockpit#91 is
   open, titled `fix(agent-view): identify herdr server...`, and does not mention Prism. The link between the
   action and this repository is not proven: CONFLICT-PRISM-01, to be resolved by the campaign owner.

Not touched (out of scope or owner-held): CONFLICT-201, CONFLICT-203, fleet rollout, any push, release, GitHub
issue creation, Notion or Drive write.
