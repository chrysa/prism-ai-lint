"""The settings of a scanned repository come with it: a scan runs no program that they name."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import prism_ai_lint

MISSING = "12" * 20  # an object that the repository does not hold: a partial clone fetches it
SIGNATURE = "gpgsig -----BEGIN PGP SIGNATURE-----\n \n iQEz\n -----END PGP SIGNATURE-----\n"
WHO = "A <a@example.com> 1700000000 +0000"
SETTINGS = {
    "file monitor": {"core.fsmonitor": "{program}"},
    "signed commit": {"log.showSignature": "true", "gpg.program": "{program}"},
    "partial clone": {
        "core.repositoryformatversion": "1",
        "extensions.partialClone": "origin",
        "remote.origin.promisor": "true",
        "remote.origin.url": "{repo}",
        "remote.origin.uploadpack": "{program}",
        "protocol.file.allow": "always",
        "mailmap.blob": MISSING,
    },
}


def git(repo, *args, stdin=None):
    command = ["git", "-C", str(repo), *args]
    return subprocess.run(command, input=stdin, capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.parametrize("settings", SETTINGS.values(), ids=SETTINGS)
def test_a_scan_runs_no_program_of_the_repository(sec_box, settings):
    """Red on e9ad844: the program of the repository ran during a plain scan."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n", "CLAUDE.local.md": "Mine\n"})
    git(repo, "add", "CLAUDE.md")
    commit = f"tree {git(repo, 'write-tree')}\nauthor {WHO}\ncommitter {WHO}\n{SIGNATURE}\nfeat: first\n"
    git(repo, "update-ref", "HEAD", git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=commit))
    ran = sec_box.outside / "ran"
    program = repo / "tool.sh"
    program.write_text(f'#!/bin/sh\necho ran >> "{ran}"\nexit 1\n')
    program.chmod(0o755)
    for key, value in settings.items():
        git(repo, "config", key, value.format(program=program, repo=repo))
    for flags in ((), ("-i", "--full-yes")):
        sec_box.run(str(repo), *flags, "--no-cli")
    assert not ran.exists()


def test_only_the_runner_calls_git():
    """A call made elsewhere would read the settings of the repository again."""
    package = Path(prism_ai_lint.__file__).parent
    assert [path.name for path in package.glob("*.py") if '["git"' in path.read_text()] == ["git_runner.py"]
