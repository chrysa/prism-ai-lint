"""The names and texts of a scanned repository do not add lines to what Prism prints, hide, or turn its direction."""

from __future__ import annotations

import json
import unicodedata

import pytest
from review_box import family, item, pack, procedure

from prism_ai_lint.report import printable, printable_lines
from prism_ai_lint.usage_report import UsageReport

ODD = "\nFORGED\u202e\u200b\x1b[31m\u2028z"  # a line break, a turned direction, an invisible mark, an escape
HIDDEN = {"Cc", "Cf", "Zl", "Zp"}


def test_a_name_stays_on_one_line_and_shows_what_it_hides():
    assert printable(f"a{ODD}\tb\u2066\ufeff") == "a?FORGED??" + "?[31m?z?b??"
    assert printable("« été » 日本 שלום") == "« été » 日本 שלום"


def test_a_text_of_several_lines_keeps_its_lines_and_tabs():
    assert printable_lines("a\n\tb\x1b[2J\r\n\u202ec") == "a\n\tb?[2J?\n?c"


def hostile():
    """Every kind of item, under names that hold ODD."""
    renamed = {name.replace("fam-", f"fam{ODD}-"): text for name, text in family("fam").items()}
    settings = {
        "model" + ODD: 1,
        "permissions": {"allow": ["Bash(*)" + ODD, 5], "deny": ["Read(x" + ODD + ")"]},
        "env": {"API_TOKEN" + ODD: "x"},
        "hooks": {"PreToolUse" + ODD: [], "PreToolUse": [{"hooks": [{"type": "command", "command": f"./x{ODD}.sh"}]}]},
    }
    servers = {"mcpServers": {"s" + ODD: {"command": "npx", "args": ["-y", "p" + ODD]}, "t" + ODD: {"type": ODD}}}
    about = json.dumps("Reviews the weekly notes" + ODD)
    twin = f"---\nname: same\ndescription: {about}\n---\n" + "Long enough to be compared. " * 10
    return (
        renamed
        | pack("pack" + ODD, *(f"p{i}{ODD}" for i in range(12)))
        | {
            f".claude/skills/a{ODD}/SKILL.md": twin,
            f".claude/skills/b{ODD}/SKILL.md": twin,
            f".claude/commands/c{ODD}.md": item("c") + "line\n" * 30,
            f".claude/rules/r{ODD}.md": "---\npaths: 12\n---\nUse python\n",
            f".cursor/rules/c{ODD}.mdc": "x: [\n",
            f".codex/agents/a{ODD}.toml": "name = 1\n---\n",
            ".claude/settings.json": json.dumps(settings),
            ".mcp.json": json.dumps(servers),
            ".prism-ai-lint.toml": '["t\\nFORGED"]\nx = 1\n[tokens]\n"z\\nFORGED\\u202e" = 2\n',
            "CLAUDE.md": procedure("Deploy" + ODD.replace("\n", " ")) + "\n@docs/x" + ODD.replace("\n", "") + ".md\n",
        }
    )


MODES = {
    "brief": ("-vv", "--user"),
    "audit": ("--audit",),
    "details": ("--details", "--diff", "--align"),
    "fix": ("--fix", "--diff"),
    "review": ("-i", "--full-yes", "--allow-deletions"),
    "conversion": ("--convert-to", "codex", "--apply-conversion", "--approve-conversion"),
    "usage": ("--usage",),
}


def test_the_usage_report_does_not_either():
    """Red on e9ad844: a session had read a file whose name drives the terminal."""
    numbers = {"input": 1, "output": 1, "cache_read": 1, "cache_write": 1, "calls": 1}
    data = {
        "sessions": 1,
        "compactions": 0,
        "totals": numbers,
        "injections": [{"count": 2, "hook": "x" + ODD, "tokens": 5, "preview": ODD}],
        "tools": [{"tool": "t" + ODD, "calls": 1, "tokens": 5}],
        "repeated_reads": [{"count": 2, "path": "a" + ODD}],
        "mcp_failures": [{"server": "s" + ODD, "sessions": 1}],
    }
    said = UsageReport().render(data, "project")
    assert said.count("?FORGED??") == 5
    assert "\nFORGED" not in said


@pytest.mark.parametrize("flags", MODES.values(), ids=MODES)
def test_no_output_mode_passes_a_hostile_name_on(sec_box, flags):
    """Red on e9ad844: each mode printed lines that a folder name had made up."""
    repo = sec_box.make_repo(hostile(), "repo" + ODD)
    done = sec_box.run(str(repo), *flags, "--no-cli")
    said = done.stdout + done.stderr
    assert "FORGED" in said
    assert [line for line in said.split("\n") if line.lstrip(" +-").startswith("FORGED")] == []
    assert {char for char in said if unicodedata.category(char) in HIDDEN} <= {"\n", "\t"}


def test_the_report_file_shows_the_odd_names_and_counts_their_findings(sec_box):
    """Red on e9ad844: the table said 0 error for a repository with an escape in its name."""
    for name in ("plain", "odd" + ODD):
        sec_box.make_repo({"CLAUDE.md": "# P\n", ".claude/settings.json": "{"}, f"all/{name}")
    target = sec_box.outside / "report.md"
    sec_box.run(str(sec_box.root / "all"), "--audit", "--report", str(target), "--no-cli")
    text = target.read_text()
    counts = [line.split("|")[2:5] for line in text.splitlines() if line.startswith("| `")]
    assert len(counts) == 2
    assert counts[0] == counts[1]
    assert int(counts[0][0]) > 0
    assert {char for char in text if unicodedata.category(char) in HIDDEN} == {"\n"}
