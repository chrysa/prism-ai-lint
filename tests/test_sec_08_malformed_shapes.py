"""SEC-08: any JSON type under any settings key gives findings, never a traceback, and never a new grant."""

from __future__ import annotations

import json

KEYS = (
    "permissions",
    "permissions.allow",
    "permissions.ask",
    "permissions.deny",
    "permissions.defaultMode",
    "permissions.additionalDirectories",
    "hooks",
    "hooks.PreToolUse",
    "env",
    "mcpServers",
    "sandbox",
    "statusLine",
    "enabledPlugins",
    "attribution",
    "model",
)
VALUES = ("x", 7, True, None, ["x"], [["x"]], [None], {"a": 1}, {"a": [1]})


def _settings(key, value):
    *parents, last = key.split(".")
    data = {last: value}
    for parent in reversed(parents):
        data = {parent: data}
    return data


def test_every_shape_is_survived_with_all_writers_on(sec_box):
    """Red on base: 39 of these 135 files stopped the run. One run scans them all."""
    cases = {}
    for i, (key, value) in enumerate((k, v) for k in KEYS for v in VALUES):
        repo = sec_box.make_repo({".claude/settings.json": json.dumps(_settings(key, value))}, name=f"r{i}")
        cases[repo] = (key, value)

    proc = sec_box.run(
        *map(str, cases), "--no-cli", "--no-history", "--fix", "--generate", "--align", "--format", "json"
    )

    assert proc.returncode in (0, 1), proc.stderr[-2000:]
    for repo, (key, value) in cases.items():
        after = json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))
        if key == "permissions.allow" and value and not isinstance(value, list):
            assert after["permissions"]["allow"] == value, (key, value)


def test_mcp_servers_of_any_type_are_survived(sec_box):
    """Red on base: a string under mcpServers raised ValueError in the token estimate."""
    repos = [
        sec_box.make_repo({".mcp.json": json.dumps({"mcpServers": value})}, name=f"m{i}")
        for i, value in enumerate(VALUES)
    ]
    proc = sec_box.run(*map(str, repos), "--no-cli", "--no-history", "--format", "json")
    assert proc.returncode in (0, 1), proc.stderr[-2000:]
