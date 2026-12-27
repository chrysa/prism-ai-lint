"""docs/json-output.md lists exactly the keys --format json prints (feedback schema v1)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "json-output.md").read_text()


def _table_keys(heading: str) -> set[str]:
    section = DOC.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `([a-z_]+)` \|", section, flags=re.MULTILINE))


def test_documented_keys_match_the_output(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# P\n\n@missing.md\n")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "prism-ai-lint.py"),
            str(tmp_path),
            *("--format", "json", "--no-update-check", "--no-history", "--no-cli"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    data = json.loads(proc.stdout)
    assert data["feedback_schema_version"] == 1
    assert set(data) == _table_keys("Top level")
    assert data["findings"], "the fixture must produce a finding"
    assert set(data["findings"][0]) == _table_keys("Finding")
