"""Writes that never leave half a file."""

from __future__ import annotations

import os
from io import FileIO
from pathlib import Path


class WholeFile:
    """A file gets all of its new content, or stays as it was: neither a full disk nor Ctrl-C may cut the
    configuration of an agent. It is written in place, so its mode, its owner and its hard links stay
    (WriteScope refuses a file of a repository that has several)."""

    @staticmethod
    def encoded(path: Path, text: str) -> bytes:
        """The bytes of text, with the line ends that the file at path has. A text can hold a file name, and a file
        name that is not UTF-8 can not be written: that raises OSError, as any other failure of a write."""
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError as error:
            raise OSError(f"{path}: the new text can not be written as UTF-8 ({error.reason})") from error
        current = path.read_bytes() if path.is_file() else b""
        crlf = current.count(b"\r\n")
        return data.replace(b"\n", b"\r\n") if crlf and crlf == current.count(b"\n") else data

    @classmethod
    def rewrite(cls, path: Path, data: bytes) -> None:
        """Replace the content of the file at path."""
        with path.open("r+b", buffering=0) as file:
            old = file.read()
            try:
                cls._fill(file, data, path)
            except BaseException:
                cls._fill(file, old, path)  # there is room for it: the file is never shortened before the end
                raise

    @classmethod
    def create(cls, path: Path, data: bytes, mode: int = 0o666) -> None:
        """Make the file. It fails when anything is at path by now, a link that leads nowhere included (F-018)."""
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb", buffering=0) as file:
            try:
                cls._fill(file, data, path)
            except BaseException:
                path.unlink()
                raise

    @staticmethod
    def _fill(file: FileIO, data: bytes, path: Path) -> None:
        try:
            file.seek(0)
            rest = memoryview(data)
            while rest:
                rest = rest[file.write(rest) :]
            file.truncate()
            os.fsync(file.fileno())
        except OSError as error:  # an open file does not know its name
            raise OSError(error.errno, error.strerror, str(path)) from error
