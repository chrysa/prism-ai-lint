"""Crash-resistant restore script writer."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path


class RestoreLog(list):
    """Undo commands, written as soon as each move happens. The script runs the last one first: when two
    actions touch one file, only that order gives the original back."""

    HEADER = b"#!/bin/sh\n# Undoes this session, last action first\n"

    def __init__(self, script: Path) -> None:
        super().__init__()
        self.script = script

    @classmethod
    def new_session(cls) -> RestoreLog:
        """The log of a new trash folder; the microseconds in its name keep parallel runs apart."""
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        return cls(Path(os.path.expanduser(f"~/.cache/prism-ai-lint/trash/{stamp}/restore.sh")))

    def append(self, line: str) -> None:
        super().append(line)
        self.script.parent.mkdir(parents=True, exist_ok=True)
        earlier = self.script.read_bytes().removeprefix(self.HEADER) if self.script.exists() else b""
        staged = self.script.with_name("restore.sh.new")
        staged.write_bytes(self.HEADER + os.fsencode(line) + b"\n" + earlier)  # file names are bytes, not text
        staged.chmod(0o755)
        staged.replace(self.script)  # at no time is the script on disk incomplete
