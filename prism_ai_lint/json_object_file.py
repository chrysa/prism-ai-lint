"""A JSON file that is read to be changed and written back."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from prism_ai_lint._runtime import dump_json, read_text


class JsonObjectFile:
    """The text and the object of a file, absent or empty included. Any other content raises OSError: taken
    for an empty object and written back, it would lose every rule it holds. So does a value that JSON can
    hold and dump_json can not write back: half an emoji, or a number too large to be read."""

    def __init__(self, path: Path) -> None:
        self.path = path
        text = read_text(path)
        try:
            data = json.loads(text or "{}", parse_float=self._finite, parse_constant=self._finite)
            dump_json(data).encode("utf-8")
        except (ValueError, RecursionError):  # RecursionError: hostile nesting (SEC-08)
            data = None
        if not isinstance(data, dict) or (text is None and path.exists()):
            raise OSError(f"{path} is not a readable JSON object; repair it first")
        self.text = text or ""
        self.data: dict[str, Any] = data

    @staticmethod
    def _finite(number: str) -> float:
        value = float(number)
        if not math.isfinite(value):
            raise ValueError(f"{number} is not a number that JSON can hold")
        return value

    def edit(self) -> dict[Path, tuple[str, str]]:
        """The (old, new) texts of the file, once data was changed."""
        return {self.path: (self.text, dump_json(self.data))}
