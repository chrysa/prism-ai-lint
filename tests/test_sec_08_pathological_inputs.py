"""SEC-08: pathological inputs (huge files, deep nesting, symlink loops, very long lines,
binary and invalid UTF-8): bounded time, a finding or a skip instead of a crash."""

from __future__ import annotations

import json
import time

BUDGET_S = 90  # generous for slow CI runners; a hang or a recursion blow-up exceeds it


def test_hostile_repo_is_scanned_without_crash_in_bounded_time(sec_box):
    """Expected: exit 0/1 (never 2+ or a traceback), valid JSON, within the time budget."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    claude = repo / ".claude"
    (claude / "skills" / "deep").mkdir(parents=True)
    (claude / "settings.json").write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")  # deep nesting
    (repo / ".mcp.json").write_bytes(b"\xff\xfe\x00garbage")  # invalid UTF-8
    (repo / "CLAUDE.md").write_text("a" * 2_000_000 + "\n", encoding="utf-8")  # huge, one long line
    (claude / "skills" / "deep" / "SKILL.md").write_text(
        "---\nname: deep\ndescription: " + "d" * 200_000 + "\n---\n", encoding="utf-8"
    )
    (claude / "agents").mkdir()
    (claude / "agents" / "loop").symlink_to(claude / "agents", target_is_directory=True)  # symlink loop
    (claude / "rules").mkdir()
    (claude / "rules" / "self.md").symlink_to(claude / "rules" / "self.md")  # self-referencing link

    start = time.monotonic()
    proc = sec_box.run(str(repo), "--no-cli", "--no-history", "--format", "json", timeout=BUDGET_S)
    elapsed = time.monotonic() - start

    assert proc.returncode in (0, 1), proc.stderr[-2000:]
    assert isinstance(json.loads(proc.stdout)["findings"], list)
    assert elapsed < BUDGET_S


def test_guard_bounds_a_huge_payload(sec_box):
    """Expected: a multi-megabyte Write payload is judged (here: blocked) without hanging."""
    repo = sec_box.make_repo({".claude/settings.json": '{"permissions": {"deny": ["Bash(rm *)"]}}\n'})
    payload = {
        "tool_name": "Write",
        "cwd": str(repo),
        "tool_input": {"file_path": str(repo / ".claude" / "settings.json"), "content": "{" + " " * 5_000_000},
    }
    proc = sec_box.run("--guard", stdin=json.dumps(payload), timeout=60)
    assert proc.returncode == 2


def test_malformed_settings_with_a_prompt_hook_script_does_not_crash(sec_box):
    """Expected: an invalid settings.json next to the APE hook script is reported, not a traceback
    (ApeHookChecker used to let the parser error escape)."""
    repo = sec_box.make_repo({".claude/settings.json": "{not json", ".claude/ape/ape_hook.py": "print('x')\n"})
    proc = sec_box.run(str(repo), "--no-cli", "--no-history", "--format", "json")
    assert proc.returncode in (0, 1), proc.stderr[-2000:]


def test_huge_integer_in_settings_does_not_crash(sec_box):
    """Expected: an integer over Python's int-string limit reads as invalid JSON, not a crash."""
    repo = sec_box.make_repo({".claude/settings.json": '{"a": ' + "1" * 5000 + "}\n"})
    proc = sec_box.run(str(repo), "--no-cli", "--no-history", "--format", "json")
    assert proc.returncode in (0, 1), proc.stderr[-2000:]


HOSTILE_JSON = "[" * 200_000
PROJECT_JSON = (
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    "hooks/hooks.json",
    ".mcp.json",
    ".codex/hooks.json",
    ".vscode/mcp.json",
    ".cursor/mcp.json",
    "package.json",
)
USER_JSON = (".claude/settings.json", ".claude/keybindings.json", ".claude.json", ".codex/hooks.json")


def test_hostile_nesting_in_every_json_file_never_crashes_the_scan(sec_box):
    """SEC-08: whichever JSON file is hostile, project or user scope, the run reports and ends; nothing is rewritten."""
    repo = sec_box.make_repo({"AGENTS.md": "# x\n", **dict.fromkeys(PROJECT_JSON, HOSTILE_JSON)})
    for rel in USER_JSON:
        target = sec_box.home / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(HOSTILE_JSON, encoding="utf-8")
    before = sec_box.snapshot(repo)
    proc = sec_box.run(str(repo), "--user", "--fix", "--generate", "--align", "--no-history", "--no-update-check")
    assert proc.returncode == 1
    after = sec_box.snapshot(repo)
    assert {rel: after[rel] for rel in PROJECT_JSON} == {rel: before[rel] for rel in PROJECT_JSON}
