"""HookChecker repairs and reports, case by case: one handler in, the expected finding and the repaired handler out."""

from __future__ import annotations

import pytest

from prism_ai_lint.hook_checker import HookChecker
from prism_ai_lint.report import Report


def _run(tmp_path, hooks, scope="project"):
    rep = Report()
    checker = HookChecker(check_env_secrets=lambda mapping, *_: dict(mapping))
    fixed = checker.check_hooks(hooks, tmp_path, tmp_path / "settings.json", rep, scope)
    return {f.code for f in rep.findings}, fixed, rep


def _handler(tmp_path, event, handler, matcher=None):
    group = {"hooks": [handler]} | ({"matcher": matcher} if matcher else {})
    codes, fixed, rep = _run(tmp_path, {event: [group]})
    kept = (fixed.get(event) or [{}])[0].get("hooks") or [None]
    return codes, kept[0], rep


def _script(tmp_path, body, mode=0o755):
    script = tmp_path / ".claude" / "hooks" / "gate.sh"
    script.parent.mkdir(parents=True)
    script.write_text(body, encoding="utf-8")
    script.chmod(mode)
    return "${CLAUDE_PROJECT_DIR}/.claude/hooks/gate.sh"


@pytest.mark.parametrize(
    ("handler", "code"),
    [
        ({"type": "nope", "command": "x"}, "HOOK_TYPE"),
        ({"type": "http"}, "HOOK_SHAPE"),
    ],
)
def test_unusable_handler_is_dropped(tmp_path, handler, code):
    codes, kept, _ = _handler(tmp_path, "PostToolUse", handler)
    assert code in codes
    assert kept is None


def test_missing_type_is_set_to_command(tmp_path):
    codes, kept, _ = _handler(tmp_path, "PostToolUse", {"command": "true"})
    assert "HOOK_NO_TYPE" in codes
    assert kept["type"] == "command"


@pytest.mark.parametrize(
    ("event", "extra", "code"),
    [
        ("SessionStart", {"if": "Bash(git *)"}, "HOOK_IF_DEAD"),
        ("PostToolUse", {"once": True}, "HOOK_ONCE"),
        ("PostToolUse", {"timeout": "10"}, "HOOK_SHAPE"),
        ("PostToolUse", {"onFailure": "explode"}, "HOOK_FIELD_VALUE"),
        ("PreToolUse", {"async": True}, "HOOK_ASYNC_GATE"),
        ("PreToolUse", {}, "HOOK_TIMEOUT"),
    ],
)
def test_handler_field_findings(tmp_path, event, extra, code):
    codes, kept, _ = _handler(tmp_path, event, {"type": "command", "command": "true", **extra})
    assert code in codes
    assert "once" not in kept


def test_if_is_accepted_on_the_skill_shell_event(tmp_path):
    handler = {"type": "command", "command": "true", "if": "Bash(rm *)", "timeout": 5}
    codes, kept, _ = _handler(tmp_path, "PreSkillShellCommand", handler, matcher="Bash|PowerShell")
    assert codes == set()
    assert kept == handler


def test_printing_the_instruction_file_at_start_is_reported(tmp_path):
    codes, _, _ = _handler(tmp_path, "SessionStart", {"type": "command", "command": "cat CLAUDE.md"})
    assert "HOOK_DUP_CONTEXT" in codes


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (".claude/hooks/gate.sh --x", ("${CLAUDE_PROJECT_DIR}/.claude/hooks/gate.sh", ["--x"])),
        ("bash -u .claude/hooks/gate.sh", ("bash", ["-u", "${CLAUDE_PROJECT_DIR}/.claude/hooks/gate.sh"])),
        ("$CLAUDE_PROJECT_DIR/.claude/hooks/gate.sh", ("${CLAUDE_PROJECT_DIR}/.claude/hooks/gate.sh", [])),
    ],
)
def test_relative_or_unquoted_command_becomes_exec_form(tmp_path, command, expected):
    _script(tmp_path, "exit 0\n")
    codes, kept, _ = _handler(tmp_path, "PostToolUse", {"type": "command", "command": command})
    assert codes & {"HOOK_RELATIVE_PATH", "HOOK_EXEC_FORM"}
    assert (kept["command"], kept["args"]) == expected


def test_shell_syntax_is_reported_but_never_rewritten(tmp_path):
    _script(tmp_path, "exit 0\n")
    command = ".claude/hooks/gate.sh | tee log"
    codes, kept, _ = _handler(tmp_path, "PostToolUse", {"type": "command", "command": command})
    assert "HOOK_RELATIVE_PATH" in codes
    assert kept["command"] == command


def test_missing_and_non_executable_scripts(tmp_path):
    codes, _, _ = _handler(tmp_path, "PostToolUse", {"type": "command", "command": "/nope/x.sh"})
    assert "HOOK_MISSING_SCRIPT" in codes
    handler = {"type": "command", "command": _script(tmp_path, "exit 0\n", 0o644), "args": []}
    codes, _, rep = _handler(tmp_path, "PostToolUse", handler)
    assert "HOOK_NOT_EXECUTABLE" in codes
    assert len(rep.chmods) == 1


@pytest.mark.parametrize(("body", "code"), [("exit 1\n", "HOOK_EXIT1"), ("exit 2\n", "HOOK_FAIL_OPEN")])
def test_gating_script_exit_codes(tmp_path, body, code):
    handler = {"type": "command", "command": _script(tmp_path, body), "args": [], "timeout": 5}
    assert code in _handler(tmp_path, "PreToolUse", handler)[0]
    assert "HOOK_FAIL_OPEN" not in _handler(tmp_path, "PreToolUse", {**handler, "onFailure": "block"})[0]


def test_http_header_variables_are_declared(tmp_path):
    handler = {"type": "http", "url": "https://example.test", "headers": {"X": "Bearer $TOKEN_A ${TOKEN_B}"}}
    codes, kept, _ = _handler(tmp_path, "PostToolUse", handler)
    assert "HOOK_HTTP_ENV" in codes
    assert kept["allowedEnvVars"] == ["TOKEN_A", "TOKEN_B"]


def test_mcp_tool_hook_at_launch_is_reported(tmp_path):
    handler = {"type": "mcp_tool", "server": "s", "tool": "t"}
    assert "HOOK_MCP_LAUNCH" in _handler(tmp_path, "SessionStart", handler)[0]


@pytest.mark.parametrize(
    ("matcher", "code", "fixed"),
    [
        ("mcp__github", "HOOK_MATCHER_MCP", "mcp__github__.*"),
        ("Task|Bash", "PERM_LEGACY_TOOL", "Agent|Bash"),
        ("Bsh", "HOOK_MATCHER_TOOL", "Bsh"),
        ("Edit.*", "HOOK_MATCHER_REGEX", "Edit.*"),
    ],
)
def test_tool_matchers(tmp_path, matcher, code, fixed):
    handler = {"type": "command", "command": "true", "timeout": 5}
    codes, out, _ = _run(tmp_path, {"PreToolUse": [{"matcher": matcher, "hooks": [handler]}]})
    assert code in codes
    assert out["PreToolUse"][0]["matcher"] == fixed


@pytest.mark.parametrize(
    "entries",
    [
        "true",
        ["true"],
        [{"type": "command", "command": "true"}],
        {"Bash": "true"},
        {"Bash": [{"type": "command", "command": "true"}]},
    ],
)
def test_older_shapes_are_normalised_to_groups(tmp_path, entries):
    _codes, out, _ = _run(tmp_path, {"PostToolUse": entries})
    assert out["PostToolUse"][0]["hooks"][0]["command"] == "true"


@pytest.mark.parametrize("entries", [3, [3]])
def test_unusable_entries_are_errors(tmp_path, entries):
    assert "HOOK_SHAPE" in _run(tmp_path, {"PostToolUse": entries})[0]
