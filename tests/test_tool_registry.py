"""--list-tools: the tool registry states what each mode does per agent tool, and stays true."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from prism_ai_lint.agent_converter import ADAPTERS
from prism_ai_lint.tool_profile import AUDIT_LEVELS, FIX_LEVELS
from prism_ai_lint.tool_registry import PROFILES, ToolRegistry

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "tool-registry.md"


def test_every_code_prefix_has_hinted_codes(linter_module):
    prefixes = {code.split("_")[0] for code in linter_module.HINTS}
    for profile in PROFILES:
        assert set(profile.codes) <= prefixes, profile.tool


def test_levels_and_adapters_are_known():
    used = {p.convert for p in PROFILES if p.convert}
    assert used == set(ADAPTERS)
    for p in PROFILES:
        assert p.audit in AUDIT_LEVELS and p.fix in FIX_LEVELS, p.tool
        assert not (p.fix == "align-only" and not p.align), p.tool
    assert len({p.tool for p in PROFILES}) == len(PROFILES)


def test_doc_table_matches_the_registry():
    text = DOC.read_text(encoding="utf-8")
    table = re.search(r"<!-- tool-registry:start -->\n(.*)\n<!-- tool-registry:end -->", text, re.S)
    assert table and table.group(1) == ToolRegistry.markdown_table()


def test_cli_lists_tools_as_text_and_json(sec_box):
    text = sec_box.run("--list-tools")
    data = json.loads(sec_box.run("--list-tools", "--format", "json").stdout)
    assert text.returncode == 0 and "| claude-code |" in text.stdout
    assert data["tool_registry_schema_version"] == 1
    assert [t["tool"] for t in data["tools"]] == [p.tool for p in PROFILES]


def test_fix_never_edits_the_files_of_tools_marked_fix_none(sec_box):
    """Expected: report-only and render-only tool files keep their bytes under --fix --generate."""
    files = {
        "AGENTS.md": "# x\n\nSee CLAUDE.md for details.\n",
        ".gemini/settings.json": '{"tools": {"autoAccept": true}, "security": {"folderTrust": {"enabled": false}}}\n',
        "GEMINI.md": "# gem\n",
        ".cursor/rules/a.mdc": "no frontmatter rule\n",
        ".github/copilot-instructions.md": "# copilot\n",
        ".windsurfrules": "rules\n",
        ".cursorrules": "legacy cursor rules\n",
    }
    repo = sec_box.make_repo(files)
    sec_box.run(str(repo), "--fix", "--generate", "--no-cli", "--no-history", "--format", "json")
    for rel, text in files.items():
        assert (repo / rel).read_text(encoding="utf-8") == text, rel
    untouched = {c for p in PROFILES if p.fix == "none" for c in p.config if not c.endswith("/")}
    assert untouched <= set(files)
    assert subprocess.run(["git", "-C", str(repo), "diff", "--quiet"], check=False).returncode == 0
