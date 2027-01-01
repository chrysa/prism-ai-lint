# Terminal review

Run `python3 prism-ai-lint.py . --interactive` (or `-i`) directly in a terminal. The
structured review shows the scanned project profiles, confidence and evidence,
filesystem readiness signals, and findings grouped by severity, category and
fix mode. Readiness signals indicate detected files or directories; they do not
claim that a project's tests or CI have passed.

| Mode | Use it for | Changes |
| --- | --- | --- |
| Default scan | Inspect findings and proposed changes | Read-only |
| `--fix` | Apply the supported safe automatic fixes | Critical content remains blocked |
| `--interactive` | Inspect and choose individual review actions | Explicit choices; critical proposals also require diff approval |
| `--format json` | Integrations, scripts and CI | Existing JSON contract; no terminal prompts |

The section selector accepts comma-separated numbers. Enter selects every
available section, `f` shows the findings board, `?` shows help and `q` exits.
Invalid selections are rejected instead of applying a default choice. Headers
show `[current/total]` across the selected sections.

The review actions cover duplicate cleanup, generated families, restructuring,
long skill descriptions, model selection and proposed MCP setup. Lowercase and
uppercase keys remain distinct: for example, `s` skips an item while `S` skips
all proposals of its kind. Inspect a duplicate's content with `v1`, `v2`, etc.

For restructuring rules or extracting procedures from instruction files, the
review shows the complete proposed diff before writing. Type exactly `approve`
to authorize that proposal. Enter, `o`, `y`, `A`, `q` and other answers at the
approval prompt refuse it. Bulk action choices never replace per-proposal
critical approval. A file changed since the approved preview is not overwritten;
review its new diff in another session. An existing destination skill is also
left for manual review.

An action is checked as a whole before its first change. When one item cannot move (its
folder is a link that leaves its repository, a name is taken in `parked/`, a folder is
read-only, a settings file is not valid JSON), the action is refused, every item stays in
place and the review goes on with the next one. The final report then lists a
`WRITE_FAILED` error, and the exit code is 1. So it does for an action that Ctrl-C stopped
half way. When a taken name or a link already rules an action out, the review says so
instead of asking, and that is no failure. Long skills are split without replacing a
file of `references/`: a taken name gets a number (`notes-2.md`). A plugin made by the
review is always a new one (`kit-skills-2`): it never adds items to a plugin that you may
have enabled already. Your items and those of a repository never form one family: what a
repository ships cannot take yours along. The advice on
duplicates only removes the copy of a text that stays (header included, `name` aside), or a
command of the same text as the skill that hides it. Items that share a name or are only
similar are yours to judge. A copy that something else still needs stays as well: a link
that stays goes through it, or it has support files that the kept copy lacks.

The policy file of a scanned repository decides about that repository only. For your own
files (skills and memory of the user scope, default model, marketplace name when there is
no local marketplace yet), the review
uses `--policy FILE`, or the policy of a scanned home or config folder, else the built-in
defaults. Procedures of your own memory (`~/.claude/CLAUDE.md`) are proposed with `--user`,
or when your home or config folder is itself scanned.

The final receipt lists performed actions, skips, refusals, failures and findings
that still need manual work. Changes trigger the existing CLI rescan. If a
session is interrupted, the receipt still reports completed actions. A pipe or
non-TTY input receives guidance to rerun in a terminal and cannot apply review
actions.

Removed files remain in the session trash. Text edits keep backup snapshots.
The displayed `restore.sh` script contains undo commands for edits, moves and the
registration of a plugin, last action first; run that script to undo them all:

- a place that holds something else since the review (another item, a link) is left alone
  and named, and the exit code is then 1. The older changes of that place wait as well, and a
  new file stays as long as the text that it took over is not back;
- start the script again once you have repaired such a place: it does what is left to do, and
  nothing twice;
- a file that was edited since gets its old text back; the edited text is kept next to the
  script as `undone-1`, `undone-2`, and so on;
- the repairs of `--fix` in the same run are not part of it: they have their own backup;
- MCP additions still use the existing explicit command confirmation and are not undone.

A change that fails half way (a full disk, Ctrl-C) leaves the file as it was.

The existing `--restore` command gives back the items that the review removed, from the
session trash. It exits with 1 when one of them could not go back, for instance because its
place holds something else.

Conversion previews are available through the dedicated `--convert-to` /
`--convert-from` route, including `--interactive`; they do not start a writable
review session. See [agent conversion](agent-conversion.md). Normal review also
shows [desktop OS observations](desktop-compatibility.md) when a supported desktop
shape is detected, with runtime compatibility explicitly unverified.

Issue #7 remains open for a fuller conversion/application wizard, project setup
proposals and expanded readiness. Existing action prompts mix French with the
English overview and structured feedback.
