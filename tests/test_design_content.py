"""Design contract content checks: user interface projects only, opt-in sections, proposal never written alone."""

from __future__ import annotations

import json

import pytest

from prism_ai_lint.design_content_checker import DesignContentChecker
from prism_ai_lint.design_messages import DESIGN_SECTIONS
from prism_ai_lint.restore_log import RestoreLog

NEW_CODES = {"DESIGN_ABSENT", "DESIGN_SECTION_MISSING", "DESIGN_RULE_UNTESTED", "DESIGN_CONTRADICTION"}
REACT = json.dumps({"dependencies": {"react": "19"}})
UI_PROJECTS = {
    "web": {"package.json": REACT},
    "web-nested": {"frontend/package.json": REACT},
    "mobile": {"package.json": json.dumps({"dependencies": {"react": "19", "react-native": "1"}})},
    "flutter": {"pubspec.yaml": "dependencies:\n  flutter:\n    sdk: flutter\n"},
    "desktop": {"requirements.txt": "PySide6\n"},
    "game-unity": {"ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6\n"},
    "game-godot": {"project.godot": "config_version=5\n"},
}
NO_UI_PROJECTS = {
    "python-cli": {"pyproject.toml": "[project.scripts]\nx = 'x:main'\n"},
    "node-library": {"package.json": json.dumps({"devDependencies": {"vite": "7", "typescript": "6"}})},
    "terminal-ui": {"package.json": json.dumps({"dependencies": {"react": "19", "ink": "6"}})},
    "example-only": {"pyproject.toml": "[project]\n", "examples/web/package.json": REACT},
    "invalid-package": {"package.json": "[1]"},
}


@pytest.fixture
def lint(linter_module, tmp_path, monkeypatch):
    """Write the files, lint, and return {code: [finding]} for the content checks."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "user-config"))
    monkeypatch.setattr(linter_module.state, "scaffold", False)
    repo = tmp_path / "repo"
    repo.mkdir()

    def run(files, **design):
        for rel, text in files.items():
            target = repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        policy = linter_module.load_policy(None, [repo])
        policy["design"].update(design)
        rep = linter_module.Report()
        linter_module.lint_repo(repo, policy, rep, False, None)
        found = {}
        for finding in rep.findings:
            if finding.code in NEW_CODES:
                found.setdefault(finding.code, []).append(finding)
        return found

    run.repo = repo
    return run


@pytest.mark.parametrize("name", UI_PROJECTS)
def test_ui_project_without_a_contract_is_reported(lint, name):
    found = lint(UI_PROJECTS[name])
    assert set(found) == {"DESIGN_ABSENT"}
    assert found["DESIGN_ABSENT"][0].level == "info"


@pytest.mark.parametrize("name", NO_UI_PROJECTS)
def test_project_without_ui_gets_no_design_finding(lint, name):
    contract = {"DESIGN.md": "# D\nWCAG AA. `--x: #000000`\n", "a.css": ":root { --x: #ffffff; }\n"}
    assert lint(NO_UI_PROJECTS[name], sections=["Navigation"]) == {}
    assert lint({**NO_UI_PROJECTS[name], **contract}, sections=["Navigation"]) == {}


@pytest.mark.parametrize(
    "text",
    [
        "Before UI work read standards/rules/design.md.",
        "Design rules: https://standards.example/design-system",
        "Read `DESIGN.md` in the parent product.",
    ],
)
def test_an_inherited_contract_satisfies_presence(lint, text):
    assert lint({**UI_PROJECTS["web"], "AGENTS.md": f"# A\n{text}\n"}) == {}


def test_configured_path_is_the_contract(lint):
    files = {**UI_PROJECTS["web"], "docs/ui.md": "# UI\n"}
    assert "DESIGN_ABSENT" in lint(files)
    assert lint(files, path="docs/ui.md") == {}


@pytest.mark.parametrize("path", ["../outside.md", "/etc/x.md", "docs/ui.txt", "", 7, None])
def test_an_unsafe_configured_path_falls_back_to_the_default(lint, path):
    found = lint(UI_PROJECTS["web"], path=path)
    assert found["DESIGN_ABSENT"][0].path == str(lint.repo / "DESIGN.md")


def test_sections_are_opt_in_and_accept_french_headings(lint):
    text = "# Design\n## Navigation\n## Accessibilit\u00e9\n## \u00c9tats vides\n```\n## Animation\n```\n"
    files = {**UI_PROJECTS["web"], "DESIGN.md": text, "w.txt": ""}
    assert "DESIGN_SECTION_MISSING" not in lint(files)
    wanted = ["navigation", "Accessibility", "Empty, loading and error states", "Animation", "Voice"]
    missing = [f.message for f in lint(files, sections=wanted)["DESIGN_SECTION_MISSING"]]
    assert len(missing) == 2
    assert "'Animation'" in missing[0]
    assert "'Voice'" in missing[1]


@pytest.mark.parametrize("sections", ["Navigation", 3, None, [1, "", "x" * 81]])
def test_malformed_sections_are_ignored(lint, sections):
    assert lint({**UI_PROJECTS["web"], "DESIGN.md": "# D\n"}, sections=sections) == {}


def test_accessibility_rule_without_a_tool(lint):
    files = {**UI_PROJECTS["web"], "DESIGN.md": "# D\nMeet WCAG 2.2 AA.\n"}
    assert set(lint(files)) == {"DESIGN_RULE_UNTESTED"}


@pytest.mark.parametrize(
    "tool",
    [
        {"package.json": json.dumps({"dependencies": {"react": "19"}, "devDependencies": {"jest-axe": "1"}})},
        {".github/workflows/ci.yml": "jobs:\n  a11y:\n    steps:\n      - run: pnpm dlx pa11y-ci\n"},
    ],
)
def test_accessibility_rule_with_a_tool(lint, tool):
    assert lint({**UI_PROJECTS["web"], "DESIGN.md": "# D\nMeet WCAG 2.2 AA.\n", **tool}) == {}


def test_token_contradiction(lint):
    contract = "# D\n| `--brand` | `#112233` |\n"
    found = lint({**UI_PROJECTS["web"], "DESIGN.md": contract, "src/theme.css": ":root { --brand: #445566; }\n"})
    assert set(found) == {"DESIGN_CONTRADICTION"}
    assert "#112233 here, #445566" in found["DESIGN_CONTRADICTION"][0].message


@pytest.mark.parametrize(
    "css",
    [
        ":root { --brand: #123; }",  # short form of the same colour
        ":root { --brand: #112233FF; }",  # opaque alpha
        ":root { --brand: #112233; } .dark { --brand: #445566; }",  # one theme agrees
        ":root { --brand: oklch(0.5 0.1 20); }",  # not comparable
        "/* --brand: #445566; */",
        "/*" * 100_000,
        ":root { --other: #445566; }",
    ],
)
def test_no_contradiction(lint, css):
    contract = "# D\n`--brand: #112233`\n"
    assert lint({**UI_PROJECTS["web"], "DESIGN.md": contract, "src/theme.css": css + "\n"}) == {}


def test_one_walk_per_run(linter_module, lint, monkeypatch):
    """The scan, the outline proposal and the dead-reference check share one repository walk."""
    lint({**UI_PROJECTS["web"], "DESIGN.md": "# D\nRun `make nope`.\n", "Makefile": "x:\n"})
    linter_module.DESIGN_CONTRACTS.shared(lint.repo)
    walks = []
    real = linter_module.DESIGN_CONTRACTS._scan

    def counting(*args):
        walks.append(args)
        return real(*args)

    monkeypatch.setattr(linter_module.DESIGN_CONTRACTS, "_scan", counting)
    monkeypatch.setattr(linter_module.state, "generate", True)
    policy = linter_module.load_policy(None, [lint.repo])
    rep = linter_module.Report()
    linter_module.lint_repo(lint.repo, policy, rep, False, None)
    linter_module.compute_proposals([], [lint.repo], policy)
    linter_module._CLAUDE_FILES.check_repo(lint.repo, rep)
    assert "INSTR_DEAD_REF" in {f.code for f in rep.findings}
    assert len(walks) == 1


def test_skeleton_has_every_section_and_no_rule():
    text = DesignContentChecker.skeleton([])
    assert [line[3:] for line in text.splitlines() if line.startswith("## ")] == list(DESIGN_SECTIONS)
    assert set(text.replace("\n\n", "\n").splitlines()[2::2]) == {"To be written."}


def test_generate_only_proposes_the_outline(sec_box):
    repo = sec_box.make_repo({"AGENTS.md": "# x\n", "package.json": REACT})
    flags = ("--no-cli", "--no-history", "--no-update-check")
    plain = json.loads(sec_box.run(str(repo), "--format", "json", *flags).stdout)
    assert "design-skeleton" not in {p["kind"] for p in plain["restructure"]}
    data = json.loads(sec_box.run(str(repo), "--fix", "--generate", "--format", "json", *flags).stdout)
    assert "design-skeleton" in {p["kind"] for p in data["restructure"]}
    assert not (repo / "DESIGN.md").exists()


def test_outline_is_written_once_and_never_over_a_file(linter_module, lint, monkeypatch, tmp_path):
    lint(UI_PROJECTS["web"])
    policy = linter_module.load_policy(None, [lint.repo])
    monkeypatch.setattr(linter_module.state, "generate", True)
    monkeypatch.setattr(linter_module, "ensure_in_scope", lambda *paths: None)
    (proposal,) = [
        p for p in linter_module.compute_proposals([], [lint.repo], policy) if p["kind"] == "design-skeleton"
    ]
    edits = linter_module.proposal_edits(proposal, policy)
    restore = RestoreLog(tmp_path / "restore.sh")
    linter_module.apply_proposal(proposal, policy, restore, tmp_path, expected_edits=edits)
    assert (lint.repo / "DESIGN.md").read_text(encoding="utf-8").startswith("# Design contract\n")
    with pytest.raises(FileExistsError):
        linter_module.proposal_edits(proposal, policy)
