"""ApiKeyScanner.check_repo: severity by git state, and which files are read."""

from __future__ import annotations

import subprocess

from prism_ai_lint.api_key_scanner import ApiKeyScanner
from prism_ai_lint.report import Report

FAKE = "sk-ant-api03-" + "Ab3Xz9Kq7Lm2Np5Rt8Wv1Yc4"  # random-looking, never issued


def _scan(repo):
    rep = Report()
    ApiKeyScanner.check_repo(repo, rep)
    assert all(FAKE not in f.message for f in rep.findings)
    return {str(f.path).removeprefix(f"{repo}/"): (f.level, "committed" in f.message) for f in rep.findings}


def test_severity_follows_the_git_state(sec_box):
    repo = sec_box.make_repo({".gitignore": "ignored.txt\n", "tracked.txt": FAKE})
    (repo / "ignored.txt").write_text(FAKE)
    (repo / "new.txt").write_text(FAKE)
    subprocess.run(["git", "-C", str(repo), "add", "tracked.txt"], check=True)
    assert _scan(repo) == {"tracked.txt": ("error", True), "ignored.txt": ("warn", False), "new.txt": ("error", False)}


def test_skipped_files(tmp_path):
    for rel in ("node_modules/a", ".claude/worktrees/b"):
        (tmp_path / rel).parent.mkdir(parents=True)
        (tmp_path / rel).write_text(FAKE)
    (tmp_path / "big").write_text(FAKE + " " * ApiKeyScanner.MAX_BYTES)
    (tmp_path / "dangling").symlink_to(tmp_path / "nowhere")
    assert _scan(tmp_path) == {}
    (tmp_path / "worktrees").mkdir()
    (tmp_path / "worktrees" / "c").write_text(FAKE)
    assert list(_scan(tmp_path)) == ["worktrees/c"]
