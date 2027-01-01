"""Small git command runner used by prism-ai-lint integrations."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType


class GitRunner:
    SETTINGS: tuple[str, ...] = ()  # options of every call, before the command
    ENVIRONMENT: Mapping[str, str] = MappingProxyType({})

    def __init__(self, root: Path) -> None:
        self.root = root

    def output(self, *args: str, timeout: int = 30) -> str | None:
        """What git prints, or None when it fails."""
        try:
            res = self.run(*args, timeout=timeout)
        except (OSError, subprocess.SubprocessError):  # no git, or a slow one
            return None
        return res.stdout if res.returncode == 0 else None

    def run(self, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *self.SETTINGS, "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            env={**os.environ, **self.ENVIRONMENT},
        )
