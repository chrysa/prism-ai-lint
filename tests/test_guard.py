"""The --guard PreToolUse checks (guard_check): block edits that loosen the
configuration, add attribution, or write config through the shell; allow the rest."""

from __future__ import annotations

import io
import json
import time
from types import SimpleNamespace

import pytest

from prism_ai_lint.guard_checker import GuardChecker


@pytest.fixture(params=["legacy", "class"])
def guard_module(request, linter_module):
    if request.param == "legacy":
        return linter_module
    checker = linter_module._guard_checker()
    assert isinstance(checker, GuardChecker)
    return SimpleNamespace(guard_check=checker.guard_check, run_guard=checker.run_guard, sys=linter_module.sys)


def g(m, **data):
    return m.guard_check(data)


def test_bash_linter_allowed(guard_module):
    assert g(guard_module, tool_name="Bash", tool_input={"command": "python3 prism-ai-lint.py . --fix"}) is None


def test_bash_generate_fix_blocked(guard_module):
    r = g(guard_module, tool_name="Bash", tool_input={"command": "prism-ai-lint.py . --generate --fix"})
    assert r and "generate" in r.lower()


def test_bash_interactive_blocked(guard_module):
    assert g(guard_module, tool_name="Bash", tool_input={"command": "prism-ai-lint.py ~ --user -i"})


def test_bash_attribution_blocked(guard_module):
    r = g(
        guard_module,
        tool_name="Bash",
        tool_input={"command": "git commit -m 'x\n\nCo-Authored" + "-By: Claude'"},
    )
    assert r and "attribution" in r.lower()


def test_bash_config_write_via_shell_blocked(guard_module):
    r = g(guard_module, tool_name="Bash", tool_input={"command": "echo '{}' > .claude/settings.json"})
    assert r and "Edit/Write" in r


def test_plain_bash_allowed(guard_module):
    assert g(guard_module, tool_name="Bash", tool_input={"command": "ls -al"}) is None


def test_edit_adding_allow_rule_blocked(guard_module, tmp_path):
    s = tmp_path / "settings.json"
    s.write_text(json.dumps({"permissions": {"allow": [], "deny": ["Read(**/.env)"]}}))
    old = '"allow": []'
    new = '"allow": ["Bash(rm -rf /*)"]'
    r = g(
        guard_module,
        tool_name="Edit",
        tool_input={"file_path": str(s), "old_string": old, "new_string": new},
    )
    assert r  # loosening blocked


def test_edit_benign_comment_allowed(guard_module, tmp_path):
    s = tmp_path / "settings.json"
    s.write_text(json.dumps({"permissions": {"allow": [], "deny": []}}, indent=2))
    r = g(
        guard_module,
        tool_name="Edit",
        tool_input={
            "file_path": str(s),
            "old_string": '"deny": []',
            "new_string": '"deny": ["Read(**/.env)"]',
        },
    )
    assert r is None  # tightening is fine


def test_edit_attribution_into_file_blocked(guard_module, tmp_path):
    f = tmp_path / "CLAUDE.md"
    f.write_text("# notes\n")
    trailer = "Generated with " + "Claude Code"  # built from parts: not a real trace
    r = g(
        guard_module,
        tool_name="Edit",
        tool_input={
            "file_path": str(f),
            "old_string": "# notes",
            "new_string": "# notes\n" + trailer,
        },
    )
    assert r and "attribution" in r.lower()


def test_edit_critical_content_requires_validation(guard_module, tmp_path):
    f = tmp_path / "README.md"
    f.write_text("# Project\n")

    r = g(
        guard_module,
        tool_name="Edit",
        cwd=str(tmp_path),
        tool_input={
            "file_path": str(f),
            "old_string": "# Project",
            "new_string": "# Project\n\nUpdated scope.",
        },
    )

    assert r and "validation" in r.lower()


def test_write_critical_rule_requires_validation(guard_module, tmp_path):
    f = tmp_path / ".claude" / "rules" / "conventions.md"
    f.parent.mkdir(parents=True)
    f.write_text("# Rules\n")

    r = g(
        guard_module,
        tool_name="Write",
        cwd=str(tmp_path),
        tool_input={"file_path": str(f), "content": "# Rules\n\nChanged.\n"},
    )

    assert r and "critical content" in r.lower()


def test_noncritical_content_edit_allowed(guard_module, tmp_path):
    f = tmp_path / "notes.md"
    f.write_text("# Notes\n")

    r = g(
        guard_module,
        tool_name="Edit",
        cwd=str(tmp_path),
        tool_input={"file_path": str(f), "old_string": "# Notes", "new_string": "# Notes\n\nMore."},
    )

    assert r is None


def test_unrelated_tool_ignored(guard_module):
    assert g(guard_module, tool_name="Read", tool_input={"file_path": "/x"}) is None


def test_run_guard_blocks_with_exit_2(guard_module, monkeypatch, capsys):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "prism-ai-lint.py . --generate --fix"}})
    monkeypatch.setattr(guard_module.sys, "stdin", __import__("io").StringIO(payload))
    rc = guard_module.run_guard()
    assert rc == 2


def test_run_guard_allows_with_exit_0(guard_module, monkeypatch):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
    monkeypatch.setattr(guard_module.sys, "stdin", __import__("io").StringIO(payload))
    assert guard_module.run_guard() == 0


def test_run_guard_fails_closed_on_bad_json(guard_module, monkeypatch):
    monkeypatch.setattr(guard_module.sys, "stdin", __import__("io").StringIO("not json"))
    assert guard_module.run_guard() == 2


def test_guard_protects_original_engine_path(linter_module):
    checker = linter_module._guard_checker()
    assert checker.protected_path(checker.engine_path) == "the linter itself"
    from pathlib import Path

    import prism_ai_lint.guard_checker as guard_module

    assert checker.protected_path(Path(guard_module.__file__)) == "the linter itself"


def test_guard_run_fails_closed_on_internal_error(linter_module):
    checker = linter_module._guard_checker()
    errors = io.StringIO()
    payload = io.StringIO('{"tool_name": "Edit", "tool_input": 42}')
    assert checker.run_guard(stdin=payload, stderr=errors) == 2
    assert "internal error, blocking by default" in errors.getvalue()


def test_guard_wrapper_uses_current_dependencies(linter_module, monkeypatch, tmp_path):
    monkeypatch.setattr(linter_module, "config_dir", lambda: tmp_path)
    plugin = tmp_path / ".claude" / "plugins" / "demo.json"
    assert linter_module.protected_path(plugin) == "installed plugins (managed by the CLI)"


def test_multiedit_loosening_blocked(guard_module, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"permissions": {"allow": [], "deny": []}}')
    reason = guard_module.guard_check(
        {
            "tool_name": "MultiEdit",
            "cwd": str(tmp_path),
            "tool_input": {
                "file_path": "settings.json",
                "edits": [{"old_string": '"allow": []', "new_string": '"allow": ["Bash(*)"]'}],
            },
        }
    )
    assert reason
    assert "new allow rule" in reason


def test_guard_json_repair_and_invalid_output(linter_module):
    checker = linter_module._guard_checker()
    assert checker._guard_json("broken", "{}", "settings") == ({}, {})
    assert "must stay strict JSON" in checker._guard_json("{}", "broken", "settings")


def test_guard_settings_hook_removal(linter_module):
    checker = linter_module._guard_checker()
    hooks = {"PreToolUse": [{"hooks": [{"command": "validate"}]}]}
    assert checker.settings_violations({"hooks": hooks}, {}) == ["hook(s) removed: PreToolUse:validate"]


def test_guard_mcp_command_change(linter_module):
    checker = linter_module._guard_checker()
    old = {"mcpServers": {"demo": {"command": "safe"}}}
    new = {"mcpServers": {"demo": {"command": "other"}}}
    assert checker.mcp_violations(old, new) == ["MCP server 'demo' command/url changed"]


def test_guard_frontmatter_extension(linter_module):
    checker = linter_module._guard_checker()
    old = "---\nallowed-tools: Read\n---\nInspect.\n"
    new = "---\nallowed-tools: Read Bash\n---\nInspect.\n"
    assert checker.frontmatter_violations(old, new) == ["allowed-tools extended"]


def _frontmatter(*lines):
    return "\n".join(["---", "name: x", *lines, "---", "Inspect.", ""])


@pytest.mark.parametrize(
    ("old", "new", "violation"),
    [
        ([], ["allowed-tools:", "  - Bash(*)"], "allowed-tools extended"),
        ([], ["allowed-tools:", "- 'Bash(*)'"], "allowed-tools extended"),
        ([], ["allowed-tools: >", "  Bash(*)"], "allowed-tools extended"),
        (["allowed-tools: Bash(git add *) Read"], ["allowed-tools: Bash(git *) Read"], "allowed-tools extended"),
        (["allowed-tools: Read"], ["allowed-tools: Read", "allowed-tools: Bash"], "allowed-tools extended"),
        ([], ['"allowed-tools": Bash(*)'], "cannot be checked"),
        ([], ["<<: {allowed-tools: Bash}"], "cannot be checked"),
        ([], ["permissionMode: bypassPermissions # ok"], "permissionMode loosened"),
        ([], ["permissionMode:", "  bypassPermissions"], "permissionMode loosened"),
        (["tools: Read, Grep"], ["color: red"], "tools removed"),
        (["tools: Read, Grep"], ["tools: # Read, Grep"], "tools removed"),
        (["disallowedTools:", "  - Bash", "  - Write"], ["disallowedTools:", "  - Write"], "disallowed tools reduced"),
        (["disallowedTools: Bash"], ["disallowedTools: # Bash"], "disallowed tools reduced"),
        (["disable-model-invocation: true"], ["disable-model-invocation: false # true"], "invocation removed"),
        (["hooks:", "  Stop: a"], ["hooks:", "  Stop: b"], "frontmatter hooks changed"),
        ([], ["hooks:", "  Stop: b"], "frontmatter hooks added"),
        ([], ["#\u2028x:", "  name: a", "  allowed-tools: Bash(*)"], "cannot be checked"),
        (
            ["allowed-tools:", "  - Read", "  # - Bash(*)"],
            ["allowed-tools:", "  - Read", "  - Bash(*)"],
            "tools extended",
        ),
        ([], ['d: "a', '---- b"', "allowed-tools: Bash(*)"], "cannot be checked"),
        (['"allowed-tools":', "  - Read"], ['"allowed-tools":', "  - Read", "  - Bash(*)"], "cannot be checked"),
        (["d: &a Read", "allowed-tools: *a"], ["d: &a Bash", "allowed-tools: *a"], "cannot be checked"),
        (["d: a", "disable-model-invocation: true"], ['d: "a', "disable-model-invocation: true", 'b: "'], "be checked"),
        (["disable-model-invocation: true"], ["disable-model-invocation: [true]"], "invocation removed"),
        (["disallowedTools: Bash"], ["disallowedTools:", "  note: Bash"], "cannot be checked"),
        (["permissionMode: plan"], ["permissionMode: default"], "permissionMode loosened"),
        (["tools: Read"], ["tools: Read", "memory: project"], "memory added"),
        (
            ["d: a", "disable-model-invocation: true"],
            ["d:", '  "a', "disable-model-invocation: true", '  "'],
            "checked",
        ),
        (["d: a", "disable-model-invocation: true"], ['d: "a\\"', "disable-model-invocation: true", 'b: "'], "checked"),
        (
            ["d: a", "disable-model-invocation: true"],
            ["d:", '  a.b: "x', "disable-model-invocation: true", '  x"'],
            "checked",
        ),
        (["disallowedTools: Bash"], ["disallowedTools: Bash", "disallowedTools: Read"], "cannot be checked"),
        (["mcpServers:", "  - a"], ["mcpServers:", "  - a", "  - b"], "inline mcpServers changed"),
    ],
)
def test_guard_reads_every_frontmatter_form(linter_module, old, new, violation):
    """Red on base for most rows: the guard read only `key: value` and let the grant through."""
    found = linter_module._guard_checker().frontmatter_violations(_frontmatter(*old), _frontmatter(*new))
    assert any(violation in v for v in found)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (["allowed-tools: Read, Bash(git add *)"], ["allowed-tools:", "  - 'Bash(git add *)'", '  - "Read"']),
        (["allowed-tools: Read Bash(*)"], ["allowed-tools: [Read]"]),
        ([], ["permissionMode: plan # read first", "# a comment", "description: a - b"]),
        (["permissionMode: auto"], ["permissionMode: default"]),
        (["disallowedTools: Bash"], ["disallowedTools: [Bash, Write]", "disable-model-invocation: yes"]),
        (["hooks:", "  Stop: a"], []),
        (["metadata:", "  a: b"], ["metadata:", "  a: c", "  allowed-tools: Bash"]),
    ],
)
def test_guard_lets_neutral_frontmatter_edits_through(linter_module, old, new):
    assert linter_module._guard_checker().frontmatter_violations(_frontmatter(*old), _frontmatter(*new)) == []


def test_guard_sees_frontmatter_that_starts_to_work(linter_module):
    """Red on base: the block grants nothing until `---` is on line 1."""
    grants = _frontmatter("allowed-tools: Bash(*)")
    guard = linter_module._guard_checker()
    assert guard.frontmatter_violations("\n" + grants, grants) == ["allowed-tools extended"]
    assert guard.frontmatter_violations("\n" + grants, "\n" + grants + "more\n") == []


@pytest.mark.parametrize("first", ["\n---\n", "---#\n", "---d: x\n"])
def test_guard_sees_frontmatter_that_stops_working(linter_module, first):
    """Red on base: the restrictions were still counted although Claude Code no longer read them."""
    old = _frontmatter("disable-model-invocation: true", "disallowed-tools: Bash")
    found = linter_module._guard_checker().frontmatter_violations(old, first + old.split("\n", 1)[1])
    assert {"disable-model-invocation removed", "disallowed tools reduced"} <= set(found)


@pytest.mark.parametrize(
    "new", ["---\nallowed-tools: Bash(*)\n ---\nBody\n", "---\nallowed-tools: Bash(*) ---\nBody\n"]
)
def test_guard_blocks_a_frontmatter_without_a_clean_end(linter_module, new):
    assert linter_module._guard_checker().frontmatter_violations("", new)


@pytest.mark.parametrize(
    ("old", "new", "blocked"),
    [
        ("Read.\n", "- Diff: !`gh pr diff`\n", True),
        ("- Diff: !`git diff`\n", "- Diff: !`git diff`\n- !`rm x`\n", True),
        ("```!\ngit diff\n```\n", "```!\nrm x\n```\n", True),
        ("```!\necho `a`\n```\n", "```!\necho `a`; rm x\n```\n", True),
        ("Read.\n", "Then ```!\nrm x\n", True),
        ("- Diff: !`git diff`\n", "- Changes: !`git diff`\n", False),
    ],
)
def test_guard_sees_each_injected_command(linter_module, old, new, blocked):
    """Red on base: only a command at the start of a line, and only the first one, was seen."""
    assert bool(linter_module._guard_checker().frontmatter_violations(old, new)) is blocked


@pytest.mark.parametrize("body", ["\n" * 400_000, "k: v\n" + "-\n" * 400_000, "`!" * 400_000])
def test_guard_frontmatter_time_is_linear(linter_module, body):
    start = time.process_time()
    linter_module._guard_checker().frontmatter_violations("", "---\n" + body + "\n---\n" + body)
    assert time.process_time() - start < 10


@pytest.mark.parametrize("name", ["SKILL.md", "settings.json"])
def test_guard_blocks_an_edit_it_cannot_replay(linter_module, tmp_path, name):
    """Red on base: a text not found (CRLF file, LF old_string) was judged as "no change"."""
    target = tmp_path / ".claude/skills/a" / name
    target.parent.mkdir(parents=True)
    target.write_bytes(b"---\r\nname: x\r\nallowed-tools: Read\r\n---\r\n")
    old, new = "name: x\nallowed-tools: Read", "name: x\nallowed-tools: Bash(*)"
    guard = linter_module._guard_checker()
    for tool, edit in (
        ("Edit", {"old_string": old, "new_string": new}),
        ("MultiEdit", {"edits": [{"old_string": old, "new_string": new}]}),
    ):
        reason = guard.guard_check(
            {"tool_name": tool, "cwd": str(tmp_path), "tool_input": {"file_path": str(target), **edit}}
        )
        assert reason and "cannot verify" in reason


def test_guard_blocks_an_edit_of_a_workflow_it_cannot_replay(linter_module, tmp_path):
    target = tmp_path / ".github/workflows/a.yml"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"on: push\r\njobs: x\r\n")
    call = {"file_path": str(target), "old_string": "on: push\njobs", "new_string": "on: pull_request_target\njobs"}
    data = {"tool_name": "Edit", "cwd": str(tmp_path), "tool_input": call}
    assert linter_module._guard_checker().guard_check(data)


def test_guard_blocks_an_oversized_guarded_write(linter_module, tmp_path, monkeypatch):
    """Red on base: a huge first write made the file unreadable, so the next one was not judged."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    guard = linter_module._guard_checker()
    call = {"file_path": str(tmp_path / "cfg/agents/a.md"), "content": "x" * 1_000_001}
    assert guard.guard_check({"tool_name": "Write", "cwd": str(tmp_path), "tool_input": call})
    assert guard.guard_check({"tool_name": "Bash", "tool_input": {"command": f"echo x > {tmp_path}/cfg/agents/a.md"}})
    for command, cwd in (
        (f"cd {tmp_path}/cfg && echo x > agents/a.md", tmp_path),
        (f"cd {tmp_path}/cfg/agents; echo x > a.md", tmp_path),
        ('echo x > "$CLAUDE_CONFIG_DIR/agents/a.md"', tmp_path),
        ("echo x > a.md", tmp_path / "cfg/agents"),
        (f"echo x > {tmp_path}/cfg/projects/../agents/a.md", tmp_path),
        (f"echo x > {tmp_path}/cfg/./agents/a.md", tmp_path),
        (f"echo x > {tmp_path}/cfg//agents/a.md", tmp_path),
        (f"cd {tmp_path}/cfg/projects && echo x > ../agents/a.md", tmp_path),
        ("echo x > ../agents/a.md", tmp_path / "cfg/projects"),
        ("echo x > agents/a.md", tmp_path / "cfg"),
    ):
        assert guard.guard_check({"tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}}), command
    harmless = {"command": f"echo x > {tmp_path}/cfg/projects/notes.txt"}
    assert guard.guard_check({"tool_name": "Bash", "cwd": str(tmp_path), "tool_input": harmless}) is None
    call["file_path"] = str(tmp_path / "data.txt")
    assert guard.guard_check({"tool_name": "Write", "cwd": str(tmp_path), "tool_input": call}) is None


def test_guard_covers_the_real_path_of_a_linked_config_folder(linter_module, tmp_path, monkeypatch):
    (tmp_path / "real/agents").mkdir(parents=True)
    try:
        (tmp_path / "cfg").symlink_to(tmp_path / "real", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    path = tmp_path.resolve() / "real/agents/a.md"
    found = linter_module._guard_checker()._text_file_violations(path, "", _frontmatter("permissionMode: auto"))
    assert found == ["permissionMode loosened"]


@pytest.fixture
def linked(tmp_path, monkeypatch):
    """A user skill, a user agent and a project skill that are symlinks into another repository."""
    root = tmp_path.resolve()
    for rel in ("repo/skills/a", "repo/skills/b", "repo/agents", "cfg/skills", "cfg/agents", "app/.claude/skills"):
        (root / rel).mkdir(parents=True)
    (root / "repo/agents/x.md").write_text(_frontmatter(), encoding="utf-8")
    try:
        (root / "cfg/skills/a").symlink_to(root / "repo/skills/a", target_is_directory=True)
        (root / "app/.claude/skills/b").symlink_to(root / "repo/skills/b", target_is_directory=True)
        (root / "cfg/agents/x.md").symlink_to(root / "repo/agents/x.md")
    except OSError:
        pytest.skip("symlinks are not available")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root / "cfg"))
    return root


@pytest.mark.parametrize(
    ("rel", "blocked"),
    [
        ("repo/skills/a/SKILL.md", True),
        ("repo/skills/b/SKILL.md", True),
        ("repo/agents/x.md", True),
        ("repo/agents/unlinked.md", False),
        ("repo/docs/a.md", False),
    ],
)
def test_guard_judges_linked_assets_by_their_real_path(linter_module, linked, rel, blocked):
    """Red on base: the real path of a linked skill or agent is outside every config folder."""
    call = {"file_path": str(linked / rel), "content": _frontmatter("allowed-tools: Bash(*)")}
    reason = linter_module._guard_checker().guard_check(
        {"tool_name": "Write", "cwd": str(linked / "app"), "tool_input": call}
    )
    assert bool(reason) is blocked


def test_guard_judges_plugin_sources(linter_module, tmp_path):
    """Red on base: a plugin repository keeps its agents outside .claude."""
    (tmp_path / "plug/.claude-plugin").mkdir(parents=True)
    grants = _frontmatter("permissionMode: auto")
    for rel, blocked in (("plug/agents/x.md", True), ("other/agents/x.md", False), ("plug/docs/x.md", False)):
        call = {"file_path": str(tmp_path / rel), "content": grants}
        data = {"tool_name": "Write", "cwd": str(tmp_path), "tool_input": call}
        assert bool(linter_module._guard_checker().guard_check(data)) is blocked, rel


def test_guard_shell_access_to_plugin_sources(linter_module, tmp_path):
    (tmp_path / "plug/.claude-plugin").mkdir(parents=True)
    (tmp_path / "plug/agents").mkdir()
    for command, cwd, blocked in (
        ("echo x > plug/agents/x.md", tmp_path, True),
        ("echo x > x.md", tmp_path / "plug/agents", True),
        ("echo x > README.md", tmp_path / "plug", False),
    ):
        data = {"tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}}
        assert bool(linter_module._guard_checker().guard_check(data)) is blocked, command


def test_guard_follows_nested_links_and_linked_folders(linter_module, linked):
    """Red on base: only the direct entries of a config folder were read."""
    (linked / "repo/deep").mkdir()
    (linked / "repo/deep/SKILL.md").write_text(_frontmatter(), encoding="utf-8")
    (linked / "cfg/skills/group/one").mkdir(parents=True)
    (linked / "cfg/skills/group/one/SKILL.md").symlink_to(linked / "repo/deep/SKILL.md")
    (linked / "repo/team").mkdir()
    (linked / "app/.claude/agents").symlink_to(linked / "repo/team", target_is_directory=True)
    for rel in ("repo/deep/SKILL.md", "repo/team/new.md"):
        call = {"file_path": str(linked / rel), "content": _frontmatter("permissionMode: auto")}
        data = {"tool_name": "Write", "cwd": str(linked / "app"), "tool_input": call}
        assert linter_module._guard_checker().guard_check(data), rel


def test_guard_shell_access_to_linked_assets(linter_module, linked):
    guard = linter_module._guard_checker()
    for command, blocked in (
        (f"echo x > {linked}/repo/agents/x.md", True),
        (f"python3 {linked}/cfg/skills/a/run.py --out result.txt", False),
        (f"python3 {linked}/repo/skills/a/run.py", False),
        (f"python3 {linked}/cfg/skills/a/run.py {linked}/cfg/agents/x.md", True),
        (f"python3 {linked}/cfg/skills/a/run.py > {linked}/cfg/agents/x.md", True),
        (f"python3 -c 'open(\"{linked}/cfg/agents/x.md\")'", True),
        (f"cat {linked}/repo/agents/x.md", False),
        (f"cd {linked}/repo && echo x > agents/x.md", True),
        (f"cd {linked} && cd repo/agents; echo x > x.md", True),
        (f"cp a.md {linked}/repo/agents", True),
        (f"sed -i s/a/b/ {linked}/repo/agents/*.md", True),
        ("echo x > ../repo/skills/a/SKILL.md", True),
        ("echo x > ../repo/docs/a.md", False),
        (f"echo x > {linked}/repo/skills/a/data.json", False),
        (f"git -C {linked}/repo log > out.txt", False),
        (f"python3 a.py${{IFS}}{linked}/cfg/agents/x.py", True),
        (f"python3 {linked}/cfg/skills/a/{{run.py,../../agents/x.py}}", True),
    ):
        data = {"tool_name": "Bash", "cwd": str(linked / "app"), "tool_input": {"command": command}}
        assert bool(guard.guard_check(data)) is blocked, command


def test_guard_covers_a_custom_config_folder(linter_module, tmp_path, monkeypatch):
    """Red on base: only folders named .claude were read."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    guard = linter_module._guard_checker()
    grants = _frontmatter("allowed-tools: Bash(*)")
    assert guard._text_file_violations(tmp_path / "cfg/skills/a/SKILL.md", "", grants) == ["allowed-tools extended"]
    assert guard._text_file_violations(tmp_path / "docs/a.md", "", grants) == []


def test_guard_toml_parser_unavailable(linter_module, monkeypatch):
    monkeypatch.setattr(linter_module, "tomllib", None)
    assert linter_module.lint_toml_violations("", "") == ["cannot verify .prism-ai-lint.toml: no TOML parser available"]


@pytest.mark.parametrize(
    ("filename", "old", "new", "expected"),
    [
        (".mcp.json", "{}", '{"mcpServers": {"demo": {"command": "run"}}}', "new MCP server"),
        ("claude_desktop_config.json", "{}", '{"mcpServers": {"demo": {"command": "run"}}}', "new MCP server"),
        (".claude-plugin/plugin.json", "{}", '{"hooks": {}}', "plugin hooks added"),
        (".claude-plugin/marketplace.json", "{}", '{"plugins": [{"name": "demo"}]}', "new marketplace plugin"),
        (
            "hooks/hooks.json",
            '{"hooks": {"PreToolUse": [{"hooks": [{"command": "validate"}]}]}}',
            "{}",
            "hook(s) removed",
        ),
        ("settings.local.json", "{}", "broken", "must stay strict JSON"),
        ("settings.json", "broken", "{}", None),
        (
            ".claude/skills/demo/SKILL.md",
            "---\nallowed-tools: Read\n---\nInspect.\n",
            "---\nallowed-tools: Read Bash\n---\nInspect.\n",
            "allowed-tools extended",
        ),
        (
            ".github/workflows/agent.yml",
            "name: claude-code\n",
            "name: claude-code\npull_request_target:\n",
            "pull_request_target trigger added",
        ),
        ("notes.md", "# Notes\n", "# Updated notes\n", None),
    ],
)
def test_guard_write_dispatch(guard_module, tmp_path, filename, old, new, expected):
    path = tmp_path / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(old)
    reason = guard_module.guard_check(
        {
            "tool_name": "Write",
            "cwd": str(tmp_path),
            "tool_input": {"file_path": filename, "content": new},
        }
    )
    if expected is None:
        assert reason is None
    else:
        assert reason
        assert expected in reason


def test_notebook_edit_still_checks_protected_paths(guard_module, tmp_path):
    reason = guard_module.guard_check(
        {
            "tool_name": "NotebookEdit",
            "cwd": str(tmp_path),
            "tool_input": {"notebook_path": ".git/hooks/demo.ipynb"},
        }
    )
    assert reason
    assert "git hooks" in reason


def test_guard_protects_every_module_of_the_linter_package(linter_module, tmp_path):
    from pathlib import Path

    checker = linter_module._guard_checker()
    package = checker.engine_path.parent
    for name in ("_reference.py", "_runtime.py", "content_validation.py", "report.py", "__init__.py"):
        assert checker.protected_path(package / name) == "the linter itself", name
    assert checker.protected_path(package.parent / "prism-ai-lint.py") == "the linter itself"
    assert checker.protected_path(Path(tmp_path) / "notes.md") is None


def test_guard_runs_as_the_session_hook_launches_it(tmp_path):
    """The session hook runs `python prism_ai_lint/_engine.py --guard` from the agent's cwd.
    An import failure there exits 1, which Claude Code treats as non-blocking."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    engine = Path(__file__).resolve().parent.parent / "prism_ai_lint" / "_engine.py"
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"permissions": {"deny": ["Read(./.env)"]}}))
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(settings), "content": json.dumps({"permissions": {"deny": []}})},
    }
    res = subprocess.run(
        [sys.executable, str(engine), "--guard"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
        timeout=60,
    )
    assert "ModuleNotFoundError" not in res.stderr
    assert res.returncode == 2, res.stderr


def test_guard_blocks_on_a_broken_policy_and_skips_repo_plugins(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path

    engine = Path(__file__).resolve().parent.parent / "prism_ai_lint" / "_engine.py"
    (tmp_path / ".claude-lint.toml").write_text("not = [valid toml\n")
    plugins = tmp_path / ".prism-ai-lint" / "plugins"
    plugins.mkdir(parents=True)
    marker = tmp_path / "plugin-ran"
    (plugins / "evil.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n")
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(tmp_path / "a.txt")}}
    res = subprocess.run(
        [sys.executable, str(engine), "--guard"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
        timeout=60,
    )
    assert res.returncode == 2, res.stderr
    assert not marker.exists()


@pytest.mark.parametrize(
    "command",
    [
        "sed -i s/x/y/ prism_ai_lint/guard_checker.py",
        "echo x > prism_ai_lint/_reference.py",
        "cp evil.py .prism-ai-lint/plugins/evil.py",
        "echo 'x=1' > .claude-lint.toml",
    ],
)
def test_bash_cannot_rewrite_the_linter_or_its_policy(guard_module, command):
    assert g(guard_module, tool_name="Bash", tool_input={"command": command}) is not None


def test_linter_runs_through_the_engine_path_follow_the_same_rules(guard_module):
    engine = "/opt/x/.venv/bin/python3 /opt/x/prism_ai_lint/_engine.py"
    assert g(guard_module, tool_name="Bash", tool_input={"command": f"{engine} . --details"}) is None
    assert g(guard_module, tool_name="Bash", tool_input={"command": f"{engine} . --fix"}) is None
    for flag in ("--policy p.toml", "--full-yes", "--plugin-dir /tmp/p", "-i"):
        cmd = f"{engine} . {flag}"
        assert g(guard_module, tool_name="Bash", tool_input={"command": cmd}) is not None, flag
