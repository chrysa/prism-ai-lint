"""SEC-08: hostile Markdown, policy and package files end in bounded time and never stop the scan."""

from __future__ import annotations

import json
import random
import re
import time

import pytest

from prism_ai_lint._markup import split_fences, strip_code, strip_html_comments
from prism_ai_lint.design_contract_checker import MENTION_PATTERN
from prism_ai_lint.project_profile import ProjectProfiler

BUDGET_S = 5  # each input took minutes, or did not end, with the regexes these functions replace
OLD_FENCE = re.compile(r"(?ms)^[ \t]*(```+|~~~+)[^\n]*\n.*?^[ \t]*\1[ \t]*$")
OLD_COMMENT = re.compile(r"<!--.*?-->", re.S)


@pytest.mark.parametrize(
    "work",
    [
        lambda: re.findall(MENTION_PATTERN % r"DESIGN\.md", "../" * 20_000 + "x"),
        lambda: strip_html_comments("<!--" * 200_000),
        lambda: strip_code("```a\n" * 100_000),
        lambda: strip_code("`" * 200_000 + "\n" + "~" * 200_000),
    ],
    ids=["mention", "comments", "fences", "long-runs"],
)
def test_hostile_text_is_linear(work):
    start = time.monotonic()
    work()
    assert time.monotonic() - start < BUDGET_S


def test_scanners_match_the_regexes_they_replace():
    rng = random.Random(8)
    parts = ["```", "````", "~~~", "```py", " ```", "x", "", "`a`", "<!--", "-->", "<!-- a -->", "\t~~~ "]
    for _ in range(3000):
        text = "\n".join(rng.choice(parts) for _ in range(rng.randrange(12)))
        assert split_fences(text)[1] == OLD_FENCE.sub("", text)
        assert strip_html_comments(text) == OLD_COMMENT.sub("", text)


@pytest.mark.parametrize("spelling", ["DESIGN.md", "./DESIGN.md", "../DESIGN.md", "../../a/b.c/DESIGN.md"])
def test_mentions_keep_every_spelling(spelling):
    assert re.findall(MENTION_PATTERN % r"DESIGN\.md", f"Read `{spelling}` first.") == [spelling]


@pytest.mark.parametrize(
    "policy",
    [
        'design = "x"',
        "freshness = 1",
        '[instructions]\ndesign_warn_lines = "x"',
        '[design]\npath = 3\nsections = "a"',
        f'[design]\npath = "{"a" * 300}.md"',
        '[design]\npath = ".git/hooks/x.md"',
        '[design]\npath = "\\u001b]0;x\\u0007.md"',
    ],
)
def test_malformed_policy_does_not_stop_the_scan(sec_box, policy):
    repo = sec_box.make_repo(
        {"AGENTS.md": "# x\n", "package.json": '{"dependencies": {"react": "1"}}', ".prism-ai-lint.toml": policy + "\n"}
    )
    flags = ("--no-cli", "--no-history", "--no-update-check")
    proc = sec_box.run(str(repo), "--generate", "--fix", "--format", "json", *flags)
    assert proc.returncode in (0, 1), proc.stderr[-2000:]
    titles = [p["title"] for p in json.loads(proc.stdout)["restructure"] if p["kind"] == "design-skeleton"]
    assert titles == ["create an outline of DESIGN.md to fill in"]


@pytest.mark.parametrize("package", ["[]", '{"dependencies": ["x"], "scripts": 3}', '"x"'])
def test_malformed_package_json_reads_as_empty(tmp_path, package):
    (tmp_path / "package.json").write_text(package, encoding="utf-8")
    assert ProjectProfiler(tmp_path).detect_profile()["kind"]
    assert ProjectProfiler(tmp_path).ui_surfaces([tmp_path / "package.json"]) == []


def test_device_behind_a_package_file_is_not_read(tmp_path):
    (tmp_path / "package.json").symlink_to("/dev/zero")
    assert ProjectProfiler(tmp_path).ui_surfaces([tmp_path / "package.json"]) == []


@pytest.mark.parametrize("target", [".git/hooks/pre-commit", "docs/new.md"])
def test_no_outline_through_a_dangling_link(linter_module, tmp_path, target):
    (tmp_path / "package.json").write_text('{"dependencies": {"react": "1"}}', encoding="utf-8")
    policy = linter_module.load_policy(None, [tmp_path])
    proposal = linter_module.DESIGN_CONTRACTS.proposal(tmp_path, policy)
    assert proposal is not None
    (tmp_path / "DESIGN.md").symlink_to(tmp_path / target)
    assert linter_module.DESIGN_CONTRACTS.proposal(tmp_path, policy) is None
    with pytest.raises(FileExistsError):
        linter_module.proposal_edits(proposal, policy)
