"""DuplicateFinder on real folders: families, copies across projects, one session at a time."""

from __future__ import annotations

from prism_ai_lint.duplicate_finder import DuplicateFinder
from prism_ai_lint.item_clusters import ItemClusters
from prism_ai_lint.report import Report

LONG = "Read the file, check every rule and report what is wrong with its line. " * 5


def _skill(root, name, desc="", body=LONG):
    folder = root / "skills" / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n{body}\n")


def _codes(user, projects):
    rep = Report()
    DuplicateFinder.check(user, projects, rep)
    return [f.code for f in rep.findings]


def test_items_of_one_template_are_a_family(tmp_path):
    for model in ("gpt-5", "gpt-6", "gpt-7"):
        desc = f"Delegate a coding task to the {model} model through the local proxy"
        _skill(tmp_path, f"ask-{model}", desc, f"Send the request to {model}. {LONG}")
    assert _codes([tmp_path], []) == ["DUP_FAMILY"]


def test_two_items_or_different_bodies_are_not_a_family(tmp_path):
    for i, body in enumerate(("one two three", "four five six", "seven eight nine")):
        _skill(tmp_path, f"ask-model{i}", "Delegate a coding task through the local proxy", body)
    members = DuplicateFinder.collect([tmp_path])
    assert not DuplicateFinder.is_generated_family(members)
    assert not DuplicateFinder.is_generated_family(members[:2])
    assert _codes([tmp_path], []) == ["DUP_SIMILAR"]


def test_projects_are_not_compared_with_each_other(tmp_path):
    """Two projects never load in one session: only a copy in many of them is worth a word."""
    projects = [tmp_path / f"p{i}" for i in range(5)]
    for root in projects:
        _skill(root, "lint-code")
    assert _codes([], projects[:4]) == []
    assert _codes([], projects) == ["DUP_ACROSS_PROJECTS"]


def test_a_user_duplicate_is_reported_once_for_all_projects(tmp_path):
    user, projects = tmp_path / "user", [tmp_path / "a", tmp_path / "b"]
    _skill(user, "lint-code")
    _skill(user, "lint-again")
    for root in projects:
        _skill(root, "other", body="short")
    assert _codes([user], projects) == ["DUP_EXACT"]


def test_synced_skills_and_missing_folders_are_left_out(tmp_path):
    _skill(tmp_path, "synced")
    assert DuplicateFinder.collect([tmp_path, tmp_path / "missing"]) == []


def test_a_cluster_keeps_its_strongest_reason():
    clusters = ItemClusters(5)
    clusters.join(0, 1, "DUP_SIMILAR")
    clusters.join(1, 2, "DUP_EXACT")
    clusters.join(0, 2, "DUP_NAME")
    assert clusters.groups() == [("DUP_EXACT", [0, 1, 2])]


def test_a_focus_ignores_the_other_pairs():
    clusters = ItemClusters(4, focus={0})
    clusters.join(1, 2, "DUP_EXACT")
    clusters.join(3, 0, "DUP_NAME")
    assert clusters.groups() == [("DUP_NAME", [0, 3])]
