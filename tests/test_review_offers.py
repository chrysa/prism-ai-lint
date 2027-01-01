"""What the -i review offers: whose items move together, whether the action can pass, and what a stopped one says."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest
from review_box import MARKETPLACE, family, item, pack, procedure, skills

from prism_ai_lint.duplicate_advice import DuplicateAdvice
from prism_ai_lint.duplicate_finder import DuplicateFinder
from prism_ai_lint.link_steps import LinkSteps


def give_to_the_user(box, files):
    for name, text in files.items():
        place = box.cfg / Path(name).relative_to(".claude")
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(text)


def everywhere(answer):
    """The same answer to each question, after the choice of all sections."""
    return lambda prompt="": "" if "Sections" in prompt else answer


# ---- whose items


@pytest.mark.parametrize("answer", ["p", "k"])
def test_an_agent_of_a_repository_makes_no_family_of_those_of_the_user(review, answer):
    """Red on 895f6b6: the two agents of the user left with it, and the prompt did not say whose they were."""
    first, second, third = family("fam").items()
    box = review(dict([third]))
    give_to_the_user(box, dict([first, second]))
    before = box.tree()
    app = box.session(reply=everywhere(answer), user_scope=True)
    assert box.tree() == before
    assert not app.failures


def test_a_family_of_the_user_moves_without_the_agent_of_a_repository(review, capsys):
    files = family("fam")
    box = review({".claude/agents/fam-9.md": files[".claude/agents/fam-0.md"].replace("fam-0", "fam-9")})
    give_to_the_user(box, files)
    box.session(reply=everywhere("p"), user_scope=True)
    plugin = box.cfg / "local-marketplace" / "plugins" / "fam" / "agents"
    assert sorted(path.name for path in plugin.iterdir()) == ["fam-0.md", "fam-1.md", "fam-2.md"]
    assert (box.claude / "agents" / "fam-9.md").is_file()
    said = capsys.readouterr().out
    assert said.count("-* · ") == 1
    assert "utilisateur · ~/.claude" in said


def test_a_repository_below_the_folder_of_the_user_is_not_the_user(review):
    """Red on 895f6b6: its newer copy of a skill won, and the one that every project loads was removed."""
    text = item("notes") + "Long enough to be compared. " * 10
    box = review({"README.md": "x\n"})
    give_to_the_user(box, {".claude/skills/notes/SKILL.md": text})
    shop = box.cfg / "plugins" / "marketplaces" / "shop"
    copy = shop / ".claude" / "skills" / "notes"
    copy.mkdir(parents=True)
    (copy / "SKILL.md").write_text(text)
    os.utime(box.cfg / "skills" / "notes" / "SKILL.md", (0, 0))
    ((why, members),) = DuplicateFinder.in_sessions([box.cfg], [shop / ".claude"])
    remove, _reason = DuplicateAdvice([shop, box.cfg]).advise(why, members)
    assert [members[i]["path"] for i in remove] == [copy]


def test_the_advice_follows_only_the_links_of_a_group(review, monkeypatch):
    """Red on 895f6b6: each group followed every link of the repository; 1,500 links took 13 seconds."""
    groups = 12
    filler = "Long enough to be compared. " * 10
    box = review(
        {
            f".claude/skills/{side}{i}/SKILL.md": item("same", body=f"B{i}") + filler
            for i in range(groups)
            for side in "ab"
        }
    )
    for i in range(40):
        box.claude.joinpath("skills", f"link{i}").symlink_to(box.outside, target_is_directory=True)
    followed = []
    follow = LinkSteps.of

    def counted(path):
        followed.append(path)
        return follow(path)

    monkeypatch.setattr(LinkSteps, "of", counted)
    assert len(box.advised()) == groups
    assert len(followed) < 40 + 5 * groups


# ---- an action that can not pass


def test_a_name_that_becomes_too_long_stops_a_plugin_before_the_moves(review):
    """Red on 895f6b6: the other agents had left the repository, and no plugin existed."""
    long = "n" * 251 + ".md"  # the name of its folder in front makes it longer than 255 bytes
    files = pack("big", "a0", "a1") | {f".claude/agents/big/{sub}/{long}": item(f"long-{sub}") for sub in "ab"}
    box = review(files)
    before = box.tree()
    with pytest.raises(OSError, match="name too long"):
        box.module._to_plugin(
            [box.repo / name for name in files],
            folder="agents",
            name="big",
            desc="",
            policy=box.policy,
            restore=box.restore,
        )
    assert not box.restore
    assert box.tree() == before


def _taken(box):
    give_to_the_user(box, {".claude/skills/deploy/SKILL.md": item("deploy")})


def _skills_elsewhere(box):
    (box.claude / "skills").symlink_to(box.outside, target_is_directory=True)


def _relative_links(box):
    (box.claude / "skills").mkdir()
    for i in range(3):
        (box.claude / "skills" / f"kit-{i}").symlink_to(f"../../.agents/skills/kit-{i}", target_is_directory=True)


def _generated_links(box):
    (box.claude / "agents").mkdir()
    for i in range(3):
        (box.claude / "agents" / f"fam-{i}.md").symlink_to(f"../../shared/fam-{i}.md")


KNOWN = {
    "name taken": ({"CLAUDE.md": procedure("Deploy")}, _taken, "already exists"),
    "outside": ({".claude/commands/go.md": "Go\n"}, _skills_elsewhere, "outside"),
    "relative links": (
        {f".agents/skills/kit-{i}/SKILL.md": item(f"kit-{i}") for i in range(3)},
        _relative_links,
        "relative link",
    ),
    "relative links of a generated family": (
        {name.replace(".claude/agents", "shared"): text for name, text in family("fam").items()},
        _generated_links,
        "relative link",
    ),
}


@pytest.mark.parametrize(("files", "obstacle", "why"), KNOWN.values(), ids=KNOWN)
@pytest.mark.parametrize("answer", ["o", "p"])
def test_an_action_that_can_not_pass_is_explained_and_not_asked(review, capsys, files, obstacle, why, answer):
    """Red on 895f6b6: an unattended run ended with 1 every time, for an action that nobody could accept."""
    box = review(files)
    obstacle(box)
    before = box.tree()
    app = box.session(reply=everywhere(answer))
    assert not app.failures
    assert box.tree() == before
    said = capsys.readouterr().out
    assert why in said or "Rien à revoir" in said


def test_an_unattended_review_of_two_sections_of_one_title_ends_well(review):
    """Red on 895f6b6: the second section failed on every run."""
    twice = procedure("Deploy", "ONE") + procedure("Deploy", "TWO").removeprefix("# P\n")
    box = review({"CLAUDE.md": twice})
    for _run in range(2):
        done = box.run(str(box.repo), "-i", "--full-yes", "--no-cli", "--no-history")
        assert "Action failed" not in done.stdout
        assert done.returncode == 0
    assert all(f"{word} step 5" in box.text() for word in ("ONE", "TWO"))


def test_a_pack_that_lost_an_agent_to_an_earlier_answer_says_so(review, capsys):
    """Red on 895f6b6: 'these files have moved already', while two of them were still there."""
    text = item("same") + "Long enough to be compared. " * 10
    box = review(pack("pack", "a0", "a1") | {f".claude/agents/pack/{name}.md": text for name in ("old", "new")})
    os.utime(box.claude / "agents" / "pack" / "old.md", (0, 0))
    app = box.session(reply=lambda prompt="": "k" if "mettre de côté" in prompt else "")
    assert app.done["doublons retirés"] == 1
    assert (box.claude / "agents" / "pack" / "a0.md").is_file()
    assert "relance la revue" in capsys.readouterr().out


def test_an_action_that_was_stopped_half_way_is_reported(review, monkeypatch, capsys):
    """Red on 895f6b6: 'aucune modification' and the exit code 0, while one agent had moved."""
    box = review(family("fam"))
    move, moved = shutil.move, []

    def stopped(source, destination):
        if moved:
            raise KeyboardInterrupt
        moved.append(source)
        return move(source, destination)

    monkeypatch.setattr(shutil, "move", stopped)
    app = box.session("", "k")
    assert len(app.failures) == 1
    assert "aucune modification" not in capsys.readouterr().out
    assert app.restore.script.is_file()


# ---- the marketplace that is there already


def _catalogue(box, name):
    place = box.cfg / MARKETPLACE
    place.parent.mkdir(parents=True)
    place.write_text(json.dumps({"name": name, "owner": {"name": "me"}, "plugins": []}))


def test_a_new_plugin_has_the_name_of_the_catalogue_that_lists_it(review):
    """Red on 895f6b6: a second name for the same folder, and the name of a plugin that was enabled already."""
    box = review(skills("kit"))
    _catalogue(box, "tools")
    folder = {"source": {"source": "directory", "path": str(box.cfg / "local-marketplace")}}
    settings = {"enabledPlugins": {"kit-skills@tools": True}, "extraKnownMarketplaces": {"tools": folder}}
    (box.cfg / "settings.json").write_text(json.dumps(settings))
    assert "kit-skills-2@tools" in box.to_plugin("skill-family")
    assert list(json.loads((box.cfg / "settings.json").read_text())["extraKnownMarketplaces"]) == ["tools"]


def test_a_catalogue_with_an_unusable_name_stops_a_plugin(review):
    box = review(skills("kit"))
    _catalogue(box, "My Tools")
    before = box.tree()
    with pytest.raises(OSError, match="My Tools"):
        box.to_plugin("skill-family")
    assert box.tree() == before
