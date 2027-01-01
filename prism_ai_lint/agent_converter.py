"""Read-only project contract conversion plans; never write critical files."""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from pathlib import Path

from prism_ai_lint.agent_contract import AgentContract
from prism_ai_lint.agents_adapter import AgentsAdapter
from prism_ai_lint.claude_adapter import ClaudeAdapter
from prism_ai_lint.codex_adapter import CodexAdapter
from prism_ai_lint.report import printable, printable_lines
from prism_ai_lint.whole_file import WholeFile

ADAPTERS = {a.name: a for a in (ClaudeAdapter(), CodexAdapter(), AgentsAdapter())}

# Product surfaces that share one project instruction mapping. The CLI, the IDE and desktop
# extensions and the GitHub action read the same CLAUDE.md and .claude/rules; the Codex CLI, IDE
# and cloud agent, and Codex in ChatGPT, read the same AGENTS.md (and AGENTS.override.md).
ALIASES = {
    "claude-code": "claude",
    "claude-code-cli": "claude",
    "codex-cli": "codex",
    "codex-ide": "codex",
    "codex-cloud": "codex",
    "chatgpt": "codex",
}
ECOSYSTEMS = (*ADAPTERS, *ALIASES)

ALREADY_CONVERTED = "target already matches the conversion; nothing to write"


def canonical(name: str | None) -> str | None:
    """Map a product surface name to the adapter that serves it; other names pass through."""
    return ALIASES.get(name, name) if name else name


class AgentConverter:
    def __init__(self, redact: Callable[[str], str]) -> None:
        self.redact = redact

    @staticmethod
    def _read(root: Path, path: Path, contract: AgentContract) -> str | None:
        rel = path.relative_to(root).as_posix()
        if any(part.is_symlink() for part in [path, *path.parents]):
            contract.warn("UNSAFE_SOURCE", rel, "Symlinked paths are not read.")
            return None
        if not path.exists():
            return None
        try:
            with path.open(encoding="utf-8", newline="") as stream:
                return stream.read()
        except (OSError, UnicodeError):
            contract.warn("UNREADABLE_SOURCE", rel, "Cannot read UTF-8 instruction content.")
            return None

    @classmethod
    def _read_target(cls, root: Path, path: Path, contract: AgentContract) -> str | None:
        """What the conversion would replace. Another name of the same file can lie anywhere, and would change too."""
        content = cls._read(root, path, contract)
        if content is not None and path.stat().st_nlink > 1:
            contract.warn("UNSAFE_TARGET", path.name, "The target has several hard links; replace it by a copy first.")
        return content

    @staticmethod
    def _inspect(contract: AgentContract, rel: str, content: str) -> None:
        if re.search(r"(?m)^---\s*$", content):
            contract.warn(
                "UNMAPPED_METADATA", rel, "Frontmatter or separators need review; conditional scope is not mapped."
            )
        if re.search(r"(?:^|\s)@[^\s`]+", content):
            contract.warn("UNRESOLVED_IMPORT", rel, "Imports are preserved verbatim but not expanded or translated.")

    def _contract(self, root: Path, source: str) -> AgentContract:
        contract = AgentContract()
        if source == "claude":
            for rel in (".claude", ".claude/rules"):
                if (root / rel).is_symlink():
                    contract.warn("UNSAFE_SOURCE", rel, "Symlinked instruction directories are not scanned.")
        for path in ADAPTERS[source].sources(root):
            content = self._read(root, path, contract)
            if content is None:
                continue
            rel = path.relative_to(root).as_posix()
            contract.add(rel, content)
            self._inspect(contract, rel, content)
        if source == "claude":
            for name in ("settings.json", "settings.local.json"):
                path = root / ".claude" / name
                if path.exists() or path.is_symlink():
                    contract.warn(
                        "UNMAPPED_CONFIG",
                        path.relative_to(root).as_posix(),
                        "Permissions, hooks and settings are not translated; source configuration is retained.",
                    )
        if not contract.documents:
            contract.warn("NO_SOURCE", ".", "No readable source instruction documents found.")
        self._duplicates(contract)
        return contract

    @staticmethod
    def _duplicates(contract: AgentContract) -> None:
        seen: dict[str, str] = {}
        for doc in contract.documents:
            for line in doc["content"].splitlines():
                rule = line.strip()
                if len(rule) < 20 or rule.startswith(("#", "<!--")):  # noqa: PLR2004
                    continue
                if rule in seen and seen[rule] != doc["path"]:
                    contract.warn(
                        "DUPLICATE_RULE",
                        doc["path"],
                        f"Repeated instruction also appears in {seen[rule]}; retained verbatim.",
                    )
                seen[rule] = doc["path"]

    def plan(self, root: Path, source: str, target: str) -> dict:
        root = root.absolute()
        contract = self._contract(root, source)
        output = contract.render()
        if target == "codex" and ((root / "AGENTS.override.md").exists() or (root / "AGENTS.override.md").is_symlink()):
            contract.warn(
                "TARGET_OVERRIDE",
                "AGENTS.override.md",
                "Codex override takes precedence over the proposed AGENTS.md; resolve manually.",
            )
        target_path = root / ADAPTERS[target].target
        existing = self._read_target(root, target_path, contract)
        if existing is not None and existing != output:
            contract.warn(
                "TARGET_CONFLICT",
                target_path.name,
                "Existing target differs; no automatic merge or replacement is proposed.",
            )
        return {
            "repository": str(root),
            "source": source,
            "target": target,
            "mapping": {
                "instruction_documents": ADAPTERS[target].target,
                "permissions_hooks_settings": "unmapped",
                "imports_conditional_scope": "manual_review",
            },
            "canonical": {
                "documents": [{"path": d["path"], "content": self.redact(d["content"])} for d in contract.documents]
            },
            "diagnostics": contract.diagnostics,
            "complete": not contract.diagnostics,
            "requires_human_validation": True,
            "applied": False,
            "output": {
                "path": target_path.name,
                "content": self.redact(output),
                "diff": self.redact(
                    "".join(
                        difflib.unified_diff(
                            (existing or "").splitlines(True),
                            output.splitlines(True),
                            fromfile=target_path.name,
                            tofile=target_path.name,
                        )
                    )
                ),
            },
            "scope": "Selected root project documents only; user, ancestor and nested directory contracts are not converted.",
        }

    def apply(
        self,
        root: Path,
        source: str,
        target: str,
        *,
        approved: bool,
        preview_existing: str | None,
        backup: Callable[[Path, str | None], None] | None = None,
    ) -> dict:
        """Write the converted target file — only with explicit human approval and
        when the preview is still fresh. The target (CLAUDE.md / AGENTS.md) is a
        critical content file, so application requires approval (issue #16); it is
        never written silently, nor through a link, which could leave the repository
        (SEC-01). Returns an outcome dict (never raises on refusal).

        preview_existing is the target content the reviewer saw; if the file has
        changed since (stale preview), the write is refused. backup, when given, is
        called before the write with (path, old_content), or (path, None) for a new
        file, so the change is undoable: when it fails, nothing is written.
        """
        root = root.absolute()
        target_path = root / ADAPTERS[target].target
        if not approved:
            return {"applied": False, "reason": "human validation required (critical content); not approved"}
        # Recompute fresh so we never write redacted content and catch late changes.
        contract = self._contract(root, source)
        if contract.diagnostics:
            return {"applied": False, "reason": self._unresolved(contract.diagnostics)}
        output = contract.render()
        seen = AgentContract()
        current = self._read_target(root, target_path, seen)
        if reason := self._target_refusal(seen=seen, current=current, output=output, preview=preview_existing):
            return {"applied": False, "reason": reason}
        try:
            data = output.encode("utf-8")  # before the undo is written: a source name may not be UTF-8
            if backup is not None:
                backup(target_path, current)
            if current is None:
                WholeFile.create(target_path, data)
            else:
                WholeFile.rewrite(target_path, data)
        except (OSError, UnicodeError) as error:
            return {"applied": False, "reason": f"write failed: {error}"}
        return {"applied": True, "path": target_path.name}

    @staticmethod
    def _unresolved(diagnostics: list[dict[str, str]]) -> str:
        """The refusal of a source, with its first cause; the preview lists every one."""
        first, *others = diagnostics
        more = f" (+{len(others)} more)" if others else ""
        cause = f"{first['code']} [{first['path']}]: {first['message']}"
        return f"unresolved diagnostics; resolve them before applying: {cause}{more}"

    @staticmethod
    def _target_refusal(*, seen: AgentContract, current: str | None, output: str, preview: str | None) -> str | None:
        """Why the target must stay as it is, or None when it can be written."""
        if seen.diagnostics:  # a link or unreadable content: no preview showed it and no backup would hold it
            return f"write refused: {seen.diagnostics[0]['message']}"
        if current == output:
            return ALREADY_CONVERTED
        if (current or "") != (preview or ""):
            return "stale preview: the target changed since it was shown; re-run"
        return None

    def render_text(self, plans: list[dict]) -> str:
        lines = ["AGENT CONVERSION PREVIEW (read-only)"]
        for plan in plans:
            lines += [f"\n{printable(plan['repository'])}: {plan['source']} -> {plan['target']}", plan["scope"]]
            for d in plan["diagnostics"]:
                lines.append(printable(f"  {d['code']} [{d['path']}]: {d['message']}"))
            lines += ["Human validation required; no files were written.", printable_lines(plan["output"]["diff"])]
        return "\n".join(lines)
