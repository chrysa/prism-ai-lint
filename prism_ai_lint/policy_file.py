"""One policy file."""

from __future__ import annotations

import copy
import re
import sys
import tomllib
from pathlib import Path

from prism_ai_lint._runtime import read_text
from prism_ai_lint.report import printable


class PolicyFile:
    """Read a policy over the built-in defaults. The file can come with a scanned repository: a value of another
    kind than the default one is left out with a warning, so that no value can stop the scan."""

    PATTERNS = ("skills.name_pattern",)

    def __init__(self, path: Path, defaults: dict) -> None:
        self.path = path
        self.defaults = defaults

    def values(self) -> dict:
        """What the file holds. Raises ValueError when it is not a policy file at all."""
        text = read_text(self.path)
        if text is None:
            raise ValueError("no readable UTF-8 text file")
        try:
            return tomllib.loads(text)
        except (ValueError, RecursionError) as error:
            raise ValueError(f"invalid TOML: {error}") from error

    def read(self) -> dict:
        """The defaults, with the values of the file over them. Raises ValueError as values() does."""
        return self._merged(self.defaults, self._typed(self.defaults, self.values()))

    def _typed(self, defaults: dict, values: dict, table: str = "") -> dict:
        """The values that have the kind of the default one. Unknown keys are kept."""
        kept = {}
        for key, value in values.items():
            default = defaults.get(key)
            if isinstance(default, dict) and isinstance(value, dict):
                kept[key] = self._typed(default, value, f"{table}{key}.")
            elif wanted := self._wanted(table + key, default, value):
                name = printable(table + key)
                print(f"warning: policy key {name!r} ignored: expected {wanted}", file=sys.stderr)
            else:
                kept[key] = value
        return kept

    def _wanted(self, name: str, default: object, value: object) -> str | None:
        """What value should have been, or None when it fits."""
        if name in self.PATTERNS and isinstance(value, str):
            try:
                re.compile(value)
            except (re.error, RecursionError, OverflowError):
                return "a regular expression"
        if isinstance(default, list):
            texts = isinstance(value, list) and all(isinstance(entry, str) for entry in value)
            return None if texts else "a list of texts"
        fits = default is None or type(value) is type(default) or (type(default) is float and type(value) is int)
        return None if fits else type(default).__name__

    @classmethod
    def _merged(cls, base: dict, over: dict) -> dict:
        merged = copy.deepcopy(base)
        for key, value in over.items():
            both = isinstance(value, dict) and isinstance(merged.get(key), dict)
            merged[key] = cls._merged(merged[key], value) if both else value
        return merged
