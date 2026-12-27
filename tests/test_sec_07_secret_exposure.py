"""SEC-07: a secret in a scanned file never appears in the text or JSON report or the
run log, and backups (which copy config files verbatim) are readable by the owner only."""

from __future__ import annotations

import json
import stat
from pathlib import Path

# Assembled at runtime so no key-shaped literal is committed; never a real credential.
FAKE_KEY = "sk-ant-api03-" + "Q7" * 40


def _repo_with_secret(sec_box):
    settings = '{\n  "env": {"ANTHROPIC_API_KEY": "' + FAKE_KEY + '"},\n  "permissions": {"deny": [],},\n}\n'
    return sec_box.make_repo({".claude/settings.json": settings, "notes.md": f"key {FAKE_KEY}\n"})


def test_secret_never_printed_in_text_json_or_log(sec_box):
    """Expected: the leak is reported (API_KEY_LEAK) but the key body is in no output."""
    repo = _repo_with_secret(sec_box)
    text = sec_box.run(str(repo), "--no-cli", "--no-history", "--all", "--details")
    data = sec_box.run(str(repo), "--no-cli", "--no-history", "--format", "json")

    assert FAKE_KEY not in text.stdout + text.stderr
    assert FAKE_KEY not in data.stdout + data.stderr
    assert any(f["code"] == "API_KEY_LEAK" for f in json.loads(data.stdout)["findings"])
    logs = Path(sec_box.home, ".cache", "prism-ai-lint", "logs")
    assert all(FAKE_KEY not in p.read_text(encoding="utf-8") for p in logs.glob("*.log"))


def test_backup_directory_is_owner_only(sec_box):
    """Expected: the backup a --fix run takes is mode 0700, so a copied secret is not world-readable."""
    repo = _repo_with_secret(sec_box)
    data = json.loads(
        sec_box.run(str(repo), "--fix", "--no-cli", "--no-history", "--no-scaffold", "--format", "json").stdout
    )

    assert data["backups"], "the fixture must trigger a repair, hence a backup"
    for where in data["backups"]:
        assert stat.S_IMODE(Path(where).stat().st_mode) == 0o700
