"""Which policy decides about what."""

from __future__ import annotations

import copy
import json
import sys
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import ClassVar

from prism_ai_lint._reference import AGENT_FIELDS, KNOWN_HOOK_EVENTS, KNOWN_SETTINGS_KEYS, KNOWN_TOOLS, SKILL_FIELDS
from prism_ai_lint._runtime import config_dir, log
from prism_ai_lint.policy_file import PolicyFile
from prism_ai_lint.report import printable


class ScanPolicies:
    """The policies of one run. A scanned repository can be hostile: its policy file counts for that repository only.
    For everything else, the user decides: --policy, or the file of a scanned config or home folder, else the
    built-in defaults (D-058)."""

    NAME = ".prism-ai-lint.toml"
    FORMER_NAMES = (".ai-lint.toml", ".claude-lint.toml", ".agent-lint.toml")
    REFERENCE: ClassVar[dict[str, set[str]]] = {
        "extra_settings_keys": KNOWN_SETTINGS_KEYS,
        "extra_hook_events": KNOWN_HOOK_EVENTS,
        "extra_tools": KNOWN_TOOLS,
        "extra_skill_fields": SKILL_FIELDS,
        "extra_agent_fields": AGENT_FIELDS,
    }

    def __init__(self, defaults: dict, given: Path | None, repos: Iterable[Path]) -> None:
        """Raises ValueError when the file that the user names (given) can not be read."""
        self.defaults = defaults
        self.repos = list(repos)
        self.problems: dict[Path, str] = {}  # files of repositories that can not be read
        self.own: dict[Path, dict] = {}  # repository -> its policy, when it has one
        if given is not None:
            self.user = self._read(given)
            return
        for repo in self.repos:
            if (file := self._file_of(repo)) is not None:
                self.own[repo] = self._read_or_default(file)
        homes = [folder for folder in (config_dir().resolve(), Path.home().resolve()) if folder in self.own]
        self.user = self.own[homes[0]] if homes else copy.deepcopy(defaults)

    def of(self, path: Path, otherwise: dict) -> dict:
        """The policy that decides about path: the one of the innermost scanned repository around it. The config
        folder of the user does not belong to a repository around it. otherwise: for a path of neither."""
        for folder in (path, *path.parents):
            if folder in self.own:
                return self.own[folder]
            if folder == config_dir() or folder in self.repos:
                return self.user
        return otherwise

    def of_run(self) -> dict:
        """The policy of what no single repository decides: the only one scanned, else the user."""
        return self.of(self.repos[0], self.user) if len(self.repos) == 1 else self.user

    def critical_files(self) -> tuple[str, ...]:
        """The [critical] extra_files of all policies: each one can only add to the files that need validation."""
        files: dict[str, None] = {}
        for policy in (self.user, *self.own.values()):
            for entry in policy["critical"]["extra_files"]:
                file = Path(entry)
                if entry and not file.is_absolute() and ".." not in file.parts:
                    files[file.as_posix()] = None
                else:
                    why = "(repo-relative path expected)"
                    print(f"warning: [critical] extra_files: ignored {entry!r} {why}", file=sys.stderr)
        return tuple(files)

    @classmethod
    @contextmanager
    def names_of(cls, policy: dict) -> Iterator[None]:
        """What policy adds to the reference data ([reference] extra_*) is known meanwhile, and not afterwards."""
        added = {key: set(policy["reference"][key]) - known for key, known in cls.REFERENCE.items()}
        for key, names in added.items():
            cls.REFERENCE[key].update(names)
        try:
            yield
        finally:
            for key, names in added.items():
                cls.REFERENCE[key].difference_update(names)

    def _file_of(self, repo: Path) -> Path | None:
        file = next((repo / name for name in (self.NAME, *self.FORMER_NAMES) if (repo / name).is_file()), None)
        if file is not None and file.name != self.NAME:
            print(f"warning: {printable(str(file))} is a former policy name; rename it to {self.NAME}", file=sys.stderr)
        return file

    def _read_or_default(self, file: Path) -> dict:
        try:
            return self._read(file)
        except ValueError as error:
            self.problems[file] = f"{error}; the built-in defaults apply"
            return copy.deepcopy(self.defaults)

    def _read(self, file: Path) -> dict:
        policy = PolicyFile(file, self.defaults).read()
        checked = policy["reference"]["docs_checked"]
        log(1, f"policy: {file}" + (f" (reference data checked {checked})" if checked else ""))
        log(3, f"resolved policy of {file}: " + json.dumps(policy, ensure_ascii=False, default=str))
        return policy
