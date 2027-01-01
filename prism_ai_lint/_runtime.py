"""Per-run state and base helpers shared by the engine and the checker modules."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from prism_ai_lint.report import Report
    from prism_ai_lint.scan_policies import ScanPolicies


@dataclass
class RunState:
    """Options set once by main(); read everywhere through `state`."""

    verbosity: int = 0
    show_diff: bool = False  # --diff: print a unified diff of every changed file
    force: bool = False  # --force: regenerate the files the tool generates from scratch (backups kept, never loosens)
    debug_log_path: Path | None = None
    debug_log_fh: Any = None
    scaffold: bool = True
    cli_version: tuple[int, ...] | None = None
    lang: str = "fr"  # brief-report language: "fr" or "en" (set from --lang / $LANG)
    progress: bool = False
    first_report: Any = None
    interactive_ran: bool = False
    show_all: bool = False
    min_level: str = "info"  # hide findings below this level in the report (--min-level)
    align: bool = False  # --align: Claude Code <-> Codex parity checks and tightening mirrors
    generate: bool = False  # --generate: also propose a design contract outline (applied only after a review)
    critical_extra: tuple[str, ...] = ()  # [critical] extra_files: repo-relative paths that need validation
    write_roots: tuple[Path, ...] | None = None  # set by main(): the only folders -i may write into (D-051)
    policies: ScanPolicies | None = None  # set by load_policy: who decides about what (D-058)


state = RunState()

_COLOR_ERR = sys.stderr.isatty()
_READ_CACHE: dict[tuple, str] = {}  # (path, mtime_ns, size) -> text; keyed on stat so a write misses


def _loc(fr: str, en: str) -> str:
    """Pick the brief-report string for the active language."""
    return en if state.lang == "en" else fr


def log(level: int, msg: str, indent: int = 0) -> None:
    if state.debug_log_fh is not None:
        timestamp = dt.datetime.now().isoformat(timespec="milliseconds")
        state.debug_log_fh.write(f"{timestamp} [{level}] {'  ' * indent}{msg}\n")
        state.debug_log_fh.flush()
    if state.verbosity >= level:
        line = f"{'  ' * indent}{ {1: '·', 2: '»', 3: 'debug'}.get(level, '·') } {msg}"
        print(f"\033[2m{line}\033[0m" if _COLOR_ERR else line, file=sys.stderr)


MAX_READ_BYTES = 5_000_000  # a config or instruction file is never this large; bigger is skipped
SKIPPED_READS: dict[str, str] = {}  # path -> reason; reported as FILE_NOT_SCANNED so a skip is never silent


def read_text(p: Path) -> str | None:
    try:
        st = p.stat()
        # Only regular files: a symlink to a device or a FIFO would block or flood the read.
        if not stat.S_ISREG(st.st_mode):
            SKIPPED_READS[str(p)] = "not a regular file (device, pipe or socket)"
            return None
        if st.st_size > MAX_READ_BYTES:
            SKIPPED_READS[str(p)] = f"larger than {MAX_READ_BYTES} bytes"
            return None
        key = (str(p), st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    hit = _READ_CACHE.get(key)
    if hit is not None:
        return hit
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if len(_READ_CACHE) > 20000:  # bound memory on huge scans  # noqa: PLR2004
        _READ_CACHE.clear()
    _READ_CACHE[key] = text
    return text


def dedupe(seq: list[str]) -> list[str]:
    seen: set[str] = set()
    return [x for x in seq if not (x in seen or seen.add(x))]  # type: ignore[func-returns-value]


def dump_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def json_section(data: dict, key: str) -> dict:
    """data[key] when it is an object, else {}: a scanned file may hold any JSON type anywhere (SEC-08)."""
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def config_dir() -> Path:
    return Path(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"))


def item_folders(repos: list[Path], user_scope: bool) -> tuple[list[Path], list[Path]]:
    """The folders of skills, agents and commands to review: the one of the user, then those of the repositories.
    The former can also be in a repository (linked dotfiles, a home under git): it is not listed a second time."""
    user = [config_dir()] if user_scope else []
    listed = [folder.resolve() for folder in user]
    return user, [folder for repo in repos if (folder := repo / ".claude").resolve() not in listed]


def strict_json(text: str) -> Any:
    """json.loads that reports hostile nesting as a JSONDecodeError (SEC-08): Python raises
    RecursionError past a few thousand levels, which no caller would expect from a parser."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise
    except RecursionError:
        raise json.JSONDecodeError("JSON nested too deeply to parse", text[:80], 0) from None
    except ValueError as error:  # e.g. an integer over the int-string conversion limit
        raise json.JSONDecodeError(f"JSON value rejected: {error}", text[:80], 0) from None


def lenient_json(raw: str) -> tuple[Any, bool]:  # noqa: C901
    """Parse JSON; on failure retry without BOM, comments and trailing commas."""
    try:
        return strict_json(raw), False
    except json.JSONDecodeError as first_error:
        text = raw.lstrip("\ufeff")
        out, i, n, in_str = [], 0, len(text), False
        while i < n:
            c = text[i]
            if in_str:
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 1
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
                out.append(c)
            elif text.startswith("//", i):
                while i < n and text[i] != "\n":
                    i += 1
                continue
            elif text.startswith("/*", i):
                end = text.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue
            else:
                out.append(c)
            i += 1
        try:
            return strict_json(re.sub(r",(\s*[}\]])", r"\1", "".join(out))), True
        except json.JSONDecodeError:
            raise first_error from None


def git(repo: Path, *args: str) -> str | None:
    log(3, "git -C " + str(repo) + " " + " ".join(args))
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout if res.returncode == 0 else None


def is_ignored(repo: Path, rel: str) -> bool:
    return git(repo, "check-ignore", "-q", "--", rel) is not None  # "--": a path is never an option


def is_tracked(repo: Path, rel: str) -> bool:
    return git(repo, "ls-files", "--error-unmatch", "--", rel) is not None


def add_gitignore(repo: Path, entry: str, rep: Report) -> None:
    gi = repo / ".gitignore"
    cur = rep.current(gi) or ""
    if entry in cur.splitlines():
        return
    new = cur + ("" if not cur or cur.endswith("\n") else "\n") + entry + "\n"
    if gi.exists() or gi in rep.edits:
        rep.edit(gi, read_text(gi) or "", new)
    else:
        rep.new_files[gi] = (new, 0o644)
    log(2, f".gitignore: add {entry}", 2)


def _writable(path: Path) -> bool:
    """True if this path (a file, or a dir to create inside) can be modified.
    Symlinked / synced skills point at a read-only store; editing them raises
    PermissionError, so the interactive review skips them instead of crashing."""
    try:
        # A skill reached through a symlink lives in a managed/synced store; treat it
        # as read-only whatever the file mode says, and check any symlinked ancestor
        # up to the skills root too (skills/<name> is often the link, not the file).
        probe = path
        for _ in range(6):
            if probe == config_dir():  # the user may keep this folder elsewhere (dotfiles)
                break
            if probe.is_symlink():
                return False
            if probe.name in ("skills", "agents", "commands") or probe == probe.parent:
                break
            probe = probe.parent
        return os.access(path.parent, os.W_OK)
    except OSError:
        return False
