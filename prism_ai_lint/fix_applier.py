"""Write the repairs a scan registered in its report."""

from __future__ import annotations

import datetime as dt
import os
import shutil
import stat
from pathlib import Path

from prism_ai_lint._runtime import log, read_text
from prism_ai_lint.report import Report
from prism_ai_lint.write_scope import WriteScope


class FixApplier:
    """Moves, chmods, edits, then new files. Fail closed per file: a path that resolves outside the roots
    (SEC-01) or a file that changed since the scan (SEC-02) is left untouched and reported as a failure;
    every target is backed up first."""

    INSTRUCTIONS = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")
    BACKUP_DIR_MODE = 0o700  # backups may hold secrets copied from the scanned config: owner only (SEC-07)

    def __init__(self, rep: Report, roots: list[Path], change_log: list[tuple[str, str, str]]) -> None:
        self.rep = rep
        self.roots = roots
        self.change_log = change_log
        self.applied: list[str] = []
        self.failures: list[tuple[str, str]] = []
        self.not_backed_up: dict[Path, str] = {}

    def run(self) -> tuple[Path | None, list[str], list[tuple[str, str]]]:
        targets = [*self.rep.edits, *self.rep.new_files, *(src for src, _ in self.rep.moves)]
        in_scope = [p for p in targets if self._out_of_scope(p) is None]  # the others are never written
        where = self.backup(in_scope, self.not_backed_up) if targets else None
        self._moves()
        if where:
            log(1, f"backup: {where}")
        self._chmods()
        self._edits()
        self._new_files()
        return where, self.applied, self.failures

    @classmethod
    def backup(cls, paths: list[Path], failed: dict[Path, str] | None = None) -> Path:
        """Copy the regular files of paths. An OSError on one of them is raised, or recorded in failed."""
        root = Path(os.path.expanduser(f"~/.cache/prism-ai-lint/{dt.datetime.now():%Y%m%dT%H%M%S%f}"))
        root.mkdir(parents=True, exist_ok=True)
        root.chmod(cls.BACKUP_DIR_MODE)  # mkdir's mode is masked by the umask; chmod is not
        for p in paths:
            if not p.is_file():  # absent, a folder, or a device whose copy would never end
                continue
            dest = root / str(p.resolve()).lstrip("/")
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)
            except OSError as e:
                if failed is None:
                    raise
                failed[p] = f"no backup ({e}); left untouched"
        return root

    @staticmethod
    def create_exclusive(path: Path, content: str) -> None:
        """Create path, failing if anything (a file or a symlink, even dangling) appeared there since the
        scope check: O_EXCL with O_NOFOLLOW closes that check-then-create window (F-018)."""
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)

    @staticmethod
    def changed_since(path: Path, old: str) -> str | None:
        """Why the file at path is no longer the text old that a change was computed from, or None."""
        current = read_text(path)
        if current is None and path.exists():
            return "the file can not be read back (not valid UTF-8, too large or not a regular file); left untouched"
        return "the file changed since the scan; left untouched" if (current or "") != old else None

    def _out_of_scope(self, path: Path) -> str | None:
        return WriteScope.refusal(path, self.roots, self.rep.owners.get(path))

    @classmethod
    def _other_kind(cls, path: Path) -> str | None:
        """Why path is a link to another kind of file than its name says: a skill header in settings.json would make
        its deny rules unreadable."""
        real = path.resolve()
        same = path.suffix.lower() == real.suffix.lower()
        if same and (path.name in cls.INSTRUCTIONS or real.name not in cls.INSTRUCTIONS):
            return None
        return f"it is a link to {real}, a file of another kind; not written"

    def _refused(self, what: str, paths: tuple[Path, ...], old: str | None = None) -> bool:
        """Record why paths[0] must not be touched and return True, else False: one of paths leaves
        the roots (SEC-01), or, for an edit (old given), the file changed since the scan (SEC-02)."""
        why = next((r for p in paths if (r := self._out_of_scope(p))), None)
        why = why or self.not_backed_up.get(paths[0])
        if why is None and old is not None:
            why = self._other_kind(paths[0]) or self.changed_since(paths[0], old)
        if why is None:
            return False
        self.failures.append((str(paths[0]), f"{what} refused: {why}"))
        return True

    def _moves(self) -> None:
        for src, dst in self.rep.moves:
            if self._refused("move", (src, dst)):
                continue
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    raise OSError(f"{dst} already exists")
                os.replace(src, dst)
                self.applied.append(f"moved {src} -> {dst}")
            except OSError as e:
                self.failures.append((str(src), f"move failed: {e}"))

    def _chmods(self) -> None:
        for p in self.rep.chmods:
            if self._refused("chmod", (p,)):
                continue
            try:
                p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                self.applied.append(f"chmod+x {p}")
            except OSError as e:
                self.failures.append((str(p), f"chmod failed: {e}"))

    def _edits(self) -> None:
        for p, (old, new) in self.rep.edits.items():
            if read_text(p) == new:  # the same file has another name in this report
                continue
            if self._refused("write", (p,), old):
                continue
            try:
                p.write_text(new, encoding="utf-8")
                if read_text(p) != new:
                    raise OSError("content not persisted (read-only mount or generated file?)")
                self.applied.append(f"updated {p}")
                self.change_log.append((str(p), old, new))
                log(1, f"wrote {p}", 1)
            except OSError as e:
                self.failures.append((str(p), f"write failed: {e}"))

    def _new_files(self) -> None:
        for p, (content, mode) in self.rep.new_files.items():
            if p.exists():  # appeared since the lint (e.g. a move): the next pass merges instead
                log(1, f"deferred {p} (now exists)", 1)
                continue
            if self._refused("create", (p,)):
                continue
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                self.create_exclusive(p, content)
                p.chmod(mode | stat.S_IRUSR)
                self.applied.append(f"created {p}")
                self.change_log.append((str(p), "", content))
                log(1, f"created {p}", 1)
            except OSError as e:
                self.failures.append((str(p), f"create failed: {e}"))
