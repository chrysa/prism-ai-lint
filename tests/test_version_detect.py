"""The version lookup never crashes the CLI: a missing, failing or slow git falls back to the dev placeholder."""

from __future__ import annotations

import os
import subprocess
from importlib import metadata
from pathlib import Path

import pytest

from prism_ai_lint import _engine


def _no_package(name: str) -> str:
    raise metadata.PackageNotFoundError(name)


@pytest.mark.parametrize(
    "error",
    [subprocess.TimeoutExpired(["git", "describe"], 2), subprocess.SubprocessError("boom"), OSError("no git")],
)
def test_version_falls_back_when_git_fails(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    def fail(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise error

    monkeypatch.setattr(metadata, "version", _no_package)
    monkeypatch.setattr(_engine.subprocess, "run", fail)
    assert _engine._detect_version() == "0.0.0-dev"


def test_version_uses_the_git_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    def tag(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout="v9.8.7\n", stderr="")

    monkeypatch.setattr(metadata, "version", _no_package)
    monkeypatch.setattr(_engine.subprocess, "run", tag)
    assert _engine._detect_version() == "9.8.7"


def test_the_lookup_does_not_write_the_index(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Red on bedbf04: git refreshed the index, and when it was stopped for being slow, its lock blocked every commit."""
    place = tmp_path / "engine.py"
    place.write_text("x = 1\n")
    who = ("-c", "user.name=t", "-c", "user.email=t@t")
    for args in (("init", "-q"), ("add", "."), (*who, "commit", "-q", "-m", "feat: first"), ("tag", "v9.8.7")):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True)
    os.utime(place, (1, 1))
    index = (tmp_path / ".git" / "index").read_bytes()
    monkeypatch.setattr(metadata, "version", _no_package)
    monkeypatch.setattr(_engine, "__file__", str(place))
    assert _engine._detect_version() == "9.8.7"
    assert (tmp_path / ".git" / "index").read_bytes() == index
