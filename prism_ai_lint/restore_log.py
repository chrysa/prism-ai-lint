"""Crash-resistant restore script writer."""

from __future__ import annotations

import datetime as dt
import os
import shlex
from collections.abc import Iterable
from pathlib import Path

from prism_ai_lint.restore_step import RestoreStep


class RestoreLog:
    """Undo commands, on disk before the change they undo. The script runs the last one first, each one once, and
    none before the later ones of the same place: only that order gives the original back."""

    OWNER_ONLY = 0o700  # the session folder holds copies of files that may be private (D-051)
    HEADER = rb"""#!/bin/sh
# Undoes this session, last action first. A place that holds something else since then is left alone and named; the
# exit code is then 1. A text that this script replaces or removes is kept first: it may have been edited since.
# After a repair, start it again: it does what is left to do, and nothing twice.
failed=0
say() { # MESSAGE: it can hold any file name, so no control character goes to the terminal
    printf '%s' "$1" | LC_ALL=C tr -c '\040-\176' '?' >&2
    echo >&2
}
left() { # MESSAGE
    say "left alone: $1"
    return 1
}
present() { # PLACE
    [ -e "$1" ] || [ -L "$1" ]
}
linked() { # PLACE: a link, or behind one. The places below had no link on their way when they were written.
    at=$1
    while [ -n "$at" ]; do
        [ -L "$at" ] && return 0
        at=${at%/*}
    done
    return 1
}
other() { # PLACE: it holds something else than a file
    linked "$1" || { present "$1" && ! [ -f "$1" ]; }
}
keep() { # FILE: its present text
    kept=1
    while present "$session/undone-$kept"; do kept=$((kept + 1)); done
    cp "$1" "$session/undone-$kept" && say "$1: the text it had until now is in $session/undone-$kept"
}
remove_folders() { # [FOLDER]...: the empty ones
    for folder in "$@"; do
        linked "$folder" || rmdir "$folder" 2>/dev/null
    done
    return 0
}
put_back() { # NOW BEFORE [FOLDER MADE FOR IT]...: an item that moved
    now=$1
    before=$2
    shift 2
    if ! present "$now" || linked "${now%/*}"; then
        present "$before" || left "$before: it is no longer at $now"
    elif present "$before" || linked "${before%/*}"; then
        left "$before: something else is there now; the item is still at $now"
    else
        mkdir -p "${before%/*}" && mv "$now" "$before" && remove_folders "$@"
    fi
}
give_back() { # PLACE COPY: a file that changed
    if other "$1"; then
        left "$1: something else is there now; its old text is in $2"
    elif ! present "$1"; then
        mkdir -p "${1%/*}" && cp "$2" "$1"
    elif ! cmp -s "$2" "$1"; then
        keep "$1" && cp "$2" "$1"
    fi
}
remove_new() { # PLACE [FOLDER MADE FOR IT]...: a file that was not there
    if other "$1"; then
        left "$1: something else is there now"
        return
    elif present "$1"; then
        keep "$1" && rm -f "$1" || return
    fi
    shift
    remove_folders "$@"
}
make_again() { # FOLDER MODE: a folder that was removed once it was empty
    if linked "$1"; then
        left "$1: a link leads there now"
    else
        mkdir -p -m "$2" "$1"
    fi
}
undo() { # STEP [LATER STEP]... -- COMMAND PLACE [WORD]...: once, and not before the later steps
    step=$1
    waits=
    shift
    while [ "$1" != -- ]; do
        present "$session/done-$1" || waits=yes
        shift
    done
    shift
    if present "$session/done-$step"; then
        return
    elif [ "$waits" ]; then
        left "$2: it stays until a later change, named above, is undone"
    else
        "$@" && true >"$session/done-$step"
    fi
}
"""
    FOOTER = b'\nexit "$failed"\n'

    def __init__(self, script: Path) -> None:
        self.script = script
        self.steps: list[RestoreStep] = []

    def __len__(self) -> int:
        return len(self.steps)

    @classmethod
    def new_session(cls) -> RestoreLog:
        """The log of a new trash folder; the microseconds in its name keep parallel runs apart."""
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        return cls(Path(os.path.expanduser(f"~/.cache/prism-ai-lint/trash/{stamp}/restore.sh")))

    def put_back(self, now: Path, before: Path, made: Iterable[Path] = ()) -> None:
        """An item goes from before to now. Every path here is a real one: no link on its way."""
        self._add("put_back", (now, before, *made), changes=(now, before))

    def give_back(self, copy: Path, place: Path, new_files: Iterable[Path] = ()) -> None:
        """A file is about to change; copy holds its old text. What leaves it may now be in new_files only, so they
        stay until it is back."""
        self._add("give_back", (place, copy), changes=(place,), holders=new_files)

    def remove_new(self, place: Path, made: Iterable[Path] = ()) -> None:
        """A file is about to be made, with the folders made for it, the deepest first."""
        self._add("remove_new", (place, *made), changes=(place,))

    def make_again(self, folder: Path, mode: int) -> None:
        """An empty folder is about to be removed."""
        self._add("make_again", (folder, f"{mode:o}"), changes=(folder,))

    def _add(
        self, function: str, words: Iterable[object], *, changes: Iterable[Path], holders: Iterable[Path] = ()
    ) -> None:
        """Write the script with this step, then keep it. When that fails, the caller has changed nothing yet."""
        number = len(self.steps) + 1
        places = tuple(map(str, changes))
        earlier = [step.before(number, (*places, *map(str, holders))) for step in self.steps]
        # Quoted: a file name of a scanned project must never become a command.
        command = " ".join([function, *(shlex.quote(str(word)) for word in words)])
        steps = [*earlier, RestoreStep(command, places)]
        self._write(steps)
        self.steps = steps

    def _write(self, steps: list[RestoreStep]) -> None:
        session = self.script.parent
        session.mkdir(parents=True, exist_ok=True)
        session.chmod(self.OWNER_ONLY)  # the umask cuts the mode of mkdir, not the one of chmod
        numbered = reversed(list(enumerate(steps, start=1)))
        lines = "".join(f"{step.line(number)} || failed=1\n" for number, step in numbered)
        staged = self.script.with_name("restore.sh.new")
        where = f"\nsession={shlex.quote(str(session.absolute()))}\n\n"
        staged.write_bytes(self.HEADER + os.fsencode(where + lines) + self.FOOTER)  # file names are bytes, not text
        staged.chmod(self.OWNER_ONLY)
        staged.replace(self.script)  # at no time is the script on disk incomplete
