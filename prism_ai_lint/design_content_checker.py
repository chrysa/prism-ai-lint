"""Content checks of a design contract, for projects with a user interface only. Reports, never writes.

- DESIGN_ABSENT: a user interface and no contract, neither local nor inherited (linked from an instruction file).
- DESIGN_SECTION_MISSING: a section the policy asks for (`[design] sections`, empty by default) has no heading.
- DESIGN_RULE_UNTESTED: the contract states an accessibility rule and no accessibility tool is configured. Judged for
  projects with a package.json only: the one place this checker can tell.
- DESIGN_CONTRADICTION: a CSS custom property has another colour in the stylesheets than in the contract.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from prism_ai_lint._markup import strip_code, strip_html_comments
from prism_ai_lint._runtime import is_ignored, read_text
from prism_ai_lint.design_messages import DESIGN_SECTIONS
from prism_ai_lint.design_scan import DesignScan
from prism_ai_lint.project_profile import ProjectProfiler
from prism_ai_lint.report import Report

MAX_SECTIONS = 40
MAX_SECTION_NAME = 80
MAX_STYLE_BYTES = 256_000
HEADING_RE = re.compile(r"^#{1,6}[ \t]+(\S[^\n]{0,300})", re.M)
INHERITED_RE = re.compile(r"design[\w-]{0,40}\.md|https?://[^\s)>\"']{0,300}design", re.I)
A11Y_RULE_RE = re.compile(r"\b(?:WCAG|a11y|ARIA|accessib\w{1,12})\b", re.I)
A11Y_TOOL_RE = re.compile(
    r"\b(?:axe-core|jest-axe|vitest-axe|cypress-axe|pa11y|lighthouse|lhci)\b|@axe-core/|jsx-a11y|vuejs-accessibility"
    r"|addon-a11y|template-accessibility|eslint-config-next|@biomejs/biome|@lhci/",
    re.I,
)
TOKEN_RULE_RE = re.compile(r"(--[A-Za-z][\w-]{0,80})[`\s:|=]{1,12}(#[0-9A-Fa-f]{3,8})\b")
TOKEN_VALUE_RE = re.compile(r"(--[A-Za-z][\w-]{0,80})[ \t]{0,8}:[ \t]{0,8}([^;{}\n]{1,200})")
HEX_RE = re.compile(r"#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})")


class DesignContentChecker:
    """Compares a contract with the project it describes."""

    @staticmethod
    def expected_sections(policy: dict) -> list[str]:
        """The policy's sections, bounded; anything that is not a list of short strings is ignored."""
        raw = policy["design"]["sections"]
        names = [s.strip() for s in raw if isinstance(s, str)] if isinstance(raw, list) else []
        return [s for s in dict.fromkeys(names) if s and len(s) <= MAX_SECTION_NAME][:MAX_SECTIONS]

    @staticmethod
    def skeleton(sections: list[str]) -> str:
        """An outline to fill in: headings only, no invented rule."""
        body = "".join(f"\n## {name}\n\nTo be written.\n" for name in sections or DESIGN_SECTIONS)
        return f"# Design contract\n{body}"

    @staticmethod
    def has_contract(scan: DesignScan, instructions: str) -> bool:
        """A local contract, a symlink to one, or an instruction file that points to an inherited one."""
        return bool(scan.designs or scan.external or INHERITED_RE.search(instructions))

    def check(self, repo: Path, contract: Path, scan: DesignScan, instructions: str, policy: dict, rep: Report) -> None:
        surfaces = ProjectProfiler(repo).ui_surfaces(scan.packages)
        if not surfaces:
            return
        if not self.has_contract(scan, instructions):
            rep.add(
                "info",
                "DESIGN_ABSENT",
                contract,
                f"user interface detected ({', '.join(surfaces)}) and no design contract, local or linked",
            )
            return
        texts = {path: strip_html_comments(read_text(path) or "") for path in scan.designs}
        if not texts:
            return  # inherited: its content is not ours to judge
        main = contract if contract in texts else scan.designs[0]
        self._sections(main, texts, policy, rep)
        self._accessibility(repo, main, texts, scan, rep)
        self._tokens(repo, texts, scan, rep)

    # -- sections --------------------------------------------------------------------------------
    @staticmethod
    def _fold(text: str) -> str:
        """Lower case, without accents, with straight apostrophes."""
        plain = unicodedata.normalize("NFKD", text.replace("\u2019", "'"))
        return "".join(c for c in plain if not unicodedata.combining(c)).lower()

    def _words(self, section: str) -> tuple[str, ...]:
        """Heading words that satisfy a section: those of the known section it names, else its own text."""
        wanted = self._fold(section)
        for name, words in DESIGN_SECTIONS.items():
            if wanted == self._fold(name) or any(word in wanted for word in words):
                return (wanted, *words)
        return (wanted,)

    def _sections(self, main: Path, texts: dict[Path, str], policy: dict, rep: Report) -> None:
        headings = [self._fold(h) for text in texts.values() for h in HEADING_RE.findall(strip_code(text))]
        for section in self.expected_sections(policy):
            if not any(word in heading for word in self._words(section) for heading in headings):
                rep.add("info", "DESIGN_SECTION_MISSING", main, f"no heading for the expected section {section!r}")

    # -- rule without a test ---------------------------------------------------------------------
    @staticmethod
    def _accessibility(repo: Path, main: Path, texts: dict[Path, str], scan: DesignScan, rep: Report) -> None:
        stated = next((path for path, text in texts.items() if A11Y_RULE_RE.search(text)), None)
        if stated is None or not scan.packages:
            return
        workflows = repo / ".github" / "workflows"
        config = [*scan.packages, *sorted(workflows.glob("*.yml")), *sorted(workflows.glob("*.yaml"))]
        if not any(A11Y_TOOL_RE.search(read_text(path) or "") for path in config):
            rep.add(
                "info",
                "DESIGN_RULE_UNTESTED",
                stated if stated != main else main,
                "accessibility rule stated, and no accessibility lint or test found in package.json or the workflows",
            )

    # -- contradiction ---------------------------------------------------------------------------
    @staticmethod
    def _colour(value: str) -> str | None:
        """A hex colour in its long lower-case form, or None for any other notation."""
        text = value.strip().lower()
        if not HEX_RE.fullmatch(text):
            return None
        digits = text[1:]
        if len(digits) <= 4:  # noqa: PLR2004
            digits = "".join(c * 2 for c in digits)
        return "#" + digits.removesuffix("ff") if len(digits) == 8 else "#" + digits  # noqa: PLR2004

    def _declared(self, repo: Path, scan: DesignScan, names: set[str]) -> dict[str, set[str | None]]:
        """Property -> every value the stylesheets give it (None: a notation that is not compared)."""
        values: dict[str, set[str | None]] = {}
        for path in scan.styles:
            try:
                if path.is_symlink() or path.stat().st_size > MAX_STYLE_BYTES:
                    continue
            except OSError:
                continue
            first, *rest = (read_text(path) or "").split("/*")
            css = first + "".join(part.partition("*/")[2] for part in rest)
            found = [(name, value) for name, value in TOKEN_VALUE_RE.findall(css) if name in names]
            if found and not is_ignored(repo, path.relative_to(repo).as_posix()):
                for name, value in found:
                    values.setdefault(name, set()).add(self._colour(value))
        return values

    def _stated(self, text: str) -> dict[str, set[str]]:
        """Property -> the hex colours a contract gives it."""
        stated: dict[str, set[str]] = {}
        for name, value in TOKEN_RULE_RE.findall(text):
            if (colour := self._colour(value)) is not None:
                stated.setdefault(name, set()).add(colour)
        return stated

    def _tokens(self, repo: Path, texts: dict[Path, str], scan: DesignScan, rep: Report) -> None:
        contracts = {path: self._stated(text) for path, text in texts.items()}
        names = {name for stated in contracts.values() for name in stated}
        declared = self._declared(repo, scan, names) if names else {}  # stylesheets are read once for all contracts
        for path, stated in contracts.items():
            for name in sorted(stated.keys() & declared.keys()):
                values = declared[name]
                if None in values or values & stated[name]:
                    continue
                rep.add(
                    "info",
                    "DESIGN_CONTRADICTION",
                    path,
                    f"{name}: {'/'.join(sorted(stated[name]))} here, "
                    f"{'/'.join(sorted(v for v in values if v))} in the stylesheets",
                )
