"""Skill and subagent frontmatter: each defect gives its finding and its repair."""

from __future__ import annotations

import pytest


@pytest.fixture
def check(linter_module, tmp_path):
    """Write {path under .claude: text}, check, return (codes, report, .claude folder)."""

    def run(files, scope="project", **skills):
        root = tmp_path / ".claude"
        for rel, text in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        policy = linter_module.load_policy(None, [])
        policy["skills"].update(skills)
        rep = linter_module.Report()
        linter_module._SKILLS.check_agent_assets(root, policy, rep, scope, tmp_path)
        return {f.code for f in rep.findings}, rep, root

    return run


BODY = "\nThis skill checks the release notes before they go out.\n"


def test_misnamed_skill_file_is_copied(check):
    codes, rep, root = check({"skills/notes/skill.md": f"---\nname: notes\n---\n{BODY}"})
    assert "SKILL_MISSING" in codes
    assert "description:" in rep.new_files[root / "skills/notes/SKILL.md"][0]


def test_folder_without_a_skill(check):
    assert "SKILL_MISSING" in check({"skills/empty/readme.txt": "x"})[0]


def test_grouping_folder_is_not_a_skill(check):
    assert "SKILL_MISSING" not in check({"skills/pack/one/SKILL.md": "x"})[0]


def test_reserved_folder(check):
    assert "SKILL_RESERVED" in check({"skills/synced/x.md": "x"})[0]


def test_user_manifest_is_reported(check):
    assert "SKILL_MANIFEST_BUG" in check({"skills/manifest.json": "{}"}, scope="user")[0]


@pytest.mark.parametrize("triggers", ["[check notes, 'review notes']", "\n  - check notes\n  - review notes"])
def test_triggers_move_to_when_to_use(check, triggers):
    text = f"---\nname: notes\ndescription: Checks notes.\ntriggers: {triggers}\nowner: me\n---\n{BODY}"
    codes, rep, root = check({"skills/notes/SKILL.md": text})
    out = rep.current(root / "skills/notes/SKILL.md")
    assert "SKILL_FIELD" in codes
    assert "check notes; review notes" in out
    assert "metadata:\n" in out
    assert "\nowner:" not in out


def test_frontmatter_defects_are_repaired(check):
    text = "\n\n---\nname: other\nagent: x\n---\nThe `deploy` skill ships the current build to staging.\n"
    codes, rep, root = check({"skills/deploy/SKILL.md": text})
    out = rep.current(root / "skills/deploy/SKILL.md")
    expected = {"FRONTMATTER_OFFSET", "SKILL_NAME", "SKILL_DESCRIPTION", "SKILL_FORK_FIELD", "SKILL_SIDE_EFFECT"}
    assert expected <= codes
    assert out.startswith("---\nname: deploy\n")
    assert "disable-model-invocation: true" in out


GRANT = "---\nname: notes\ndescription: Checks notes.\n{}\n---\n" + BODY


@pytest.mark.parametrize(
    ("rel", "text", "code"),
    [
        ("skills/notes/SKILL.md", GRANT.format("allowed_tools: Bash(*)"), "SKILL_FIELD"),
        ("skills/notes/SKILL.md", GRANT.format("allowedTools:\n  - Bash(*)"), "SKILL_FIELD"),
        ("skills/notes/SKILL.md", "\n" + GRANT.format("allowed-tools: Bash(*)"), "FRONTMATTER_OFFSET"),
        ("skills/notes/SKILL.md", "\n" + GRANT.format("hooks:\n  Stop: x"), "FRONTMATTER_OFFSET"),
        ("skills/notes/skill.md", GRANT.format("allowed-tools: Bash(*)"), "SKILL_MISSING"),
        ("agents/notes.md", GRANT.format("permission-mode: bypassPermissions"), "AGENT_FIELD"),
        ("agents/notes.md", "\n" + GRANT.format("permissionMode: acceptEdits"), "FRONTMATTER_OFFSET"),
        ("agents/notes.md", "\n" + GRANT.format("mcpServers:\n  - x"), "FRONTMATTER_OFFSET"),
    ],
)
def test_an_ignored_grant_is_reported_and_never_switched_on(check, rel, text, code):
    """Red on base: the repair made Claude Code read the grant."""
    _codes, rep, root = check({rel: text})
    held = [f for f in rep.findings if f.code == code]
    assert held and not any(f.fixable for f in held)
    assert (root / "skills/notes/SKILL.md") not in rep.new_files
    assert rep.current(root / rel) == text


def test_misspelt_restrictions_are_still_repaired(check):
    files = {
        "skills/notes/SKILL.md": GRANT.format("disallowed_tools: Bash"),
        "agents/rev.md": GRANT.format("permission_mode: plan\nallowed-tools: Read").replace("notes", "rev", 1),
    }
    _codes, rep, root = check(files)
    assert "disallowed-tools: Bash" in rep.current(root / "skills/notes/SKILL.md")
    out = rep.current(root / "agents/rev.md")
    assert "permissionMode: plan" in out and "\ntools: Read" in out


def test_flat_skill_with_a_grant_is_not_moved(linter_module, tmp_path):
    skills = tmp_path / ".claude/skills"
    skills.mkdir(parents=True)
    (skills / "a.md").write_text(GRANT.format("allowed-tools: Bash(*)"), encoding="utf-8")
    (skills / "b.md").write_text(GRANT.format("license: MIT"), encoding="utf-8")
    rep = linter_module.Report()
    linter_module.check_misplaced(tmp_path, rep)
    assert [src.name for src, _ in rep.moves] == ["b.md"]


def test_invalid_folder_name_and_portable_limits(check):
    text = f"---\ndescription: {'d' * 1100}\neffort: low\n---\n{BODY}"
    codes, _rep, _root = check({"skills/Bad_Name/SKILL.md": text}, portable=True)
    assert {"SKILL_NAME", "SKILL_PORTABILITY"} <= codes


def test_long_listing(check):
    codes, _rep, _root = check({"skills/notes/SKILL.md": f"---\ndescription: {'d' * 5000}\n---\n{BODY}"})
    assert "SKILL_DESCRIPTION" in codes


def test_subagent_repairs(check):
    text = "\n---\nallowed-tools: Task, Read, Nope\ncolour: red\n---\nReviews the changed files for defects.\n"
    codes, rep, root = check({"agents/rev.md": text})
    out = rep.current(root / "agents/rev.md")
    assert {"FRONTMATTER_OFFSET", "AGENT_FIELD", "AGENT_FRONTMATTER", "PERM_LEGACY_TOOL"} <= codes
    assert "name: rev" in out
    assert "tools: Agent, Read, Nope" in out


def test_subagent_name_that_is_not_loaded(check):
    text = f"---\nname: a:b\ndescription: d\n---\n{BODY}"
    assert "AGENT_NAME_SKIPPED" in check({"agents/a.md": text})[0]


def test_pack_field_is_not_reported_per_file(check):
    files = {f"agents/a{i}.md": f"---\nname: a{i}\ndescription: d\npack: p\n---\n{BODY}" for i in range(10)}
    assert "AGENT_FIELD" not in check(files)[0]


def test_command_without_description_and_shadowed(check):
    files = {
        "skills/notes/SKILL.md": f"---\nname: notes\ndescription: Checks notes.\n---\n{BODY}",
        "commands/notes.md": "Do it.\n",
    }
    assert {"COMMAND_SHADOWED", "COMMAND_FRONTMATTER"} <= check(files)[0]
