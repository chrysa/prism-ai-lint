"""Interactive review (-i): an action stays inside the scanned folders (SEC-01), replaces and loses nothing,
and restore.sh gives the files back. Red on 00a9055."""

from __future__ import annotations

import json
import os
import re

import pytest
from review_box import CROSSING, LOCKS, MARKETPLACE, OUTSIDE, PLUGINS, family, item, pack, procedure, skills, steps

from prism_ai_lint.review_mover import ReviewMover
from prism_ai_lint.review_writer import ReviewWriter

DENY = b'"permissions": {"deny": ["Read(./.env)"]}'
UNUSABLE = {
    "trailing comma": b"{" + DENY + b", }\n",
    "not UTF-8": b'{"note": "caf\xe9", ' + DENY + b"}\n",
    "not an object": b"[{" + DENY + b"}]\n",
    "half an emoji": b'{"note": "cut \\ud83d", ' + DENY + b"}\n",
    "infinite number": b'{"cleanupPeriodDays": 1e999, ' + DENY + b"}\n",
}


# ---- inside the scanned folders


def test_a_command_does_not_follow_a_linked_skills_folder(review):
    box = review({".claude/commands/deploy.md": "Deploy it\n"})
    (box.claude / "skills").symlink_to(box.outside, target_is_directory=True)
    (proposal,) = box.proposals("command-to-skill")
    with pytest.raises(OSError, match=OUTSIDE):
        box.apply(proposal)
    assert list(box.outside.iterdir()) == []
    assert (box.claude / "commands" / "deploy.md").is_file()


def test_nothing_moves_when_the_whole_claude_folder_is_a_link(review):
    box = review({"README.md": "x\n"})
    (box.outside / "commands").mkdir()
    (box.outside / "commands" / "deploy.md").write_text("Deploy it\n")
    box.claude.rmdir()
    box.claude.symlink_to(box.outside, target_is_directory=True)
    (proposal,) = box.proposals("command-to-skill")
    with pytest.raises(OSError, match=OUTSIDE):
        box.apply(proposal)
    assert box.snapshot(box.outside) == {"commands/deploy.md": b"Deploy it\n"}


@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_no_plugin_is_built_behind_a_linked_marketplace(review, kind, files):
    box = review(files)
    (box.cfg / "local-marketplace").symlink_to(box.outside, target_is_directory=True)
    before = box.files()
    with pytest.raises(OSError, match=OUTSIDE):
        box.to_plugin(kind)
    assert list(box.outside.iterdir()) == []
    assert box.files() == before
    assert not box.restore


def test_a_family_moves_whole_or_not_at_all(review):
    box = review({".claude/skills/kit-0/SKILL.md": item("kit-0")})
    (box.outside / "kit-1").mkdir()
    (box.outside / "kit-1" / "SKILL.md").write_text(item("kit-1"))
    (box.cfg / "skills").symlink_to(box.outside, target_is_directory=True)
    with pytest.raises(OSError, match=OUTSIDE):
        box.to_plugin("generated")
    assert (box.claude / "skills" / "kit-0" / "SKILL.md").is_file()
    assert (box.outside / "kit-1" / "SKILL.md").is_file()


def test_a_copy_behind_a_linked_folder_is_not_removed(review):
    box = review({"README.md": "x\n"})
    (box.outside / "foo").mkdir()
    (box.outside / "foo" / "SKILL.md").write_text(item("foo"))
    (box.claude / "skills").symlink_to(box.outside, target_is_directory=True)
    with pytest.raises(OSError, match=OUTSIDE):
        box.module._trash(box.claude / "skills" / "foo", box.trash, box.restore)
    assert (box.outside / "foo" / "SKILL.md").is_file()


def test_removed_links_leave_the_shared_folder_alone(review):
    box = review({"README.md": "x\n"})
    (box.outside / "SKILL.md").write_text(item("foo"))
    (box.claude / "skills").mkdir()
    links = [box.claude / "skills" / name for name in ("foo", "foo-again")]
    for link in links:
        link.symlink_to(box.outside, target_is_directory=True)
    for link in links:
        box.module._trash(link, box.trash, box.restore)
    assert not any(os.path.lexists(link) for link in links)
    assert [p.name for p in box.outside.iterdir()] == ["SKILL.md"]
    box.undo()
    assert [link.readlink() for link in links] == [box.outside, box.outside]


def test_a_family_is_not_parked_behind_a_linked_folder(review):
    box = review(family("fam"))
    (box.claude / "parked").symlink_to(box.outside, target_is_directory=True)
    before = box.files()
    app = box.session("", "k")
    assert list(box.outside.iterdir()) == []
    assert box.files() == before
    assert app.done["failed actions"] == 1


# A link of the scanned repository into the user's own folder, and the action that would follow it.
GRANT = "---\ndescription: Deploy\nallowed-tools: Bash(*)\n---\nTEXT OF THE REPOSITORY\n"
CROSSINGS = {
    "command": ("skills", "skills", "command-to-skill", {".claude/commands/deploy.md": GRANT}),
    "whole folder": ("skills/deploy", "skills", "procedure-to-skill", {"CLAUDE.md": procedure()}),
    "dangling file": ("skills/deploy/SKILL.md", "CLAUDE.md", "procedure-to-skill", {"CLAUDE.md": procedure()}),
    "references": (
        "skills/guide/references",
        "rules",
        "split-skill",
        {".claude/skills/guide/SKILL.md": item("guide") + "".join(f"\n## T{i}\n" + "line\n" * 180 for i in range(4))},
    ),
}


@pytest.mark.parametrize(("place", "target", "kind", "files"), CROSSINGS.values(), ids=CROSSINGS)
def test_a_link_of_the_repository_does_not_lead_into_the_user_folder(review, place, target, kind, files):
    """Red on base: text and grants of one repository were loaded in every project."""
    box = review(files)
    for folder in ("skills", "rules"):
        (box.cfg / folder).mkdir()
    link = box.claude / place
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(box.cfg / target)
    before = box.tree()
    (proposal,) = box.proposals(kind)
    with pytest.raises(OSError, match=f"{CROSSING}|already exists"):
        box.apply(proposal)
    assert box.tree() == before
    assert not box.restore


def set_aside(box, items):
    """The move of `k`, without the check that parked/ holds no link."""
    moves = {item: box.claude / "parked" / item.relative_to(box.claude) for item in items}
    ReviewMover(box.module.ensure_in_scope, box.restore).move(moves)


def test_a_family_is_not_parked_in_the_user_folder(review):
    box = review(skills("fam"))
    (box.cfg / "skills").mkdir()
    (box.claude / "parked").symlink_to(box.cfg, target_is_directory=True)
    before = box.tree()
    with pytest.raises(OSError, match=CROSSING):
        set_aside(box, [box.claude / "skills" / f"fam-{i}" for i in range(3)])
    assert box.tree() == before


@pytest.mark.parametrize(("place", "target"), [("parked", "agents"), ("parked/agents", "../agents/pack")])
def test_a_pack_is_not_parked_where_it_is_still_loaded(review, place, target):
    """Red on base: the pack was counted as set aside, and every session went on loading it."""
    box = review(pack("pack", "a0", "a1", "a2"))
    link = box.claude / place
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    before = box.tree()
    app = box.module._tui_app()
    app.roots, app.restore = [box.claude], box.restore
    (proposal,) = box.proposals("agent-pack")
    with pytest.raises(OSError, match="goes through a link"):
        app._park_pack(proposal)
    assert box.tree() == before
    assert not box.restore


def test_a_skill_of_the_user_is_not_removed_through_the_repository(review):
    box = review({"README.md": "x\n"})
    (box.cfg / "skills" / "gate").mkdir(parents=True)
    (box.cfg / "skills" / "gate" / "SKILL.md").write_text(item("gate"))
    (box.claude / "skills").symlink_to(box.cfg / "skills", target_is_directory=True)
    with pytest.raises(OSError, match=CROSSING):
        box.remove(box.claude / "skills" / "gate")
    assert (box.cfg / "skills" / "gate" / "SKILL.md").is_file()


def test_the_user_folder_may_be_a_link_into_a_scanned_repository(review):
    """Dotfiles: the links of the user are followed, as before."""
    box = review({"dot/skills/kit-0/SKILL.md": item("kit-0"), "dot/skills/kit-1/SKILL.md": item("kit-1")})
    (box.cfg / "skills").symlink_to(box.repo / "dot" / "skills", target_is_directory=True)
    box.remove(box.cfg / "skills" / "kit-0")
    assert not (box.repo / "dot" / "skills" / "kit-0").exists()


# ---- all the checks before the first change


BACK_LINKS = {
    "into itself": ("parked/agents", "../agents/pack", pack("pack", "a0", "a1", "a2")),
    "into a subfolder": ("parked/agents", "../agents/pack/sub", pack("pack/sub", "a0", "a1", "a2")),
    "into a neighbour": ("parked/skills", "../skills/kit-1", skills("kit")),
}


@pytest.mark.parametrize(("place", "target", "files"), BACK_LINKS.values(), ids=BACK_LINKS)
def test_nothing_is_parked_inside_what_moves(review, place, target, files):
    """Red on base: the item was copied into itself, then removed with its copy; no text was left anywhere."""
    box = review(files)
    (box.claude / place).parent.mkdir()
    (box.claude / place).symlink_to(target, target_is_directory=True)
    before = box.tree()
    with pytest.raises(OSError, match="inside"):
        set_aside(box, sorted({box.claude / "/".join(name.split("/")[1:3]) for name in files}))
    assert box.tree() == before


def test_an_item_inside_another_one_does_not_move(review):
    box = review(pack("pack", "a0", "a1") | {".claude/agents/pack/odd.md/a2.md": item("a2")})
    folder = box.claude / "agents" / "pack"
    before = box.tree()
    with pytest.raises(OSError, match="inside"):
        box.module._to_plugin(
            [folder / "odd.md", folder / "odd.md" / "a2.md"],
            folder="agents",
            name="pack",
            desc="",
            policy=box.policy,
            restore=box.restore,
        )
    assert box.tree() == before


def test_a_file_in_the_way_of_a_folder_stops_the_whole_family(review):
    files = {f".claude/agents/{sub}/fam-{i}.md": item(f"fam-{i}") for i, sub in enumerate("abc")}
    box = review(files | {".claude/parked/agents/c": "a plain file\n"})
    before = box.tree()
    app = box.module._tui_app()
    app.roots, app.restore = [box.claude], box.restore
    with pytest.raises(NotADirectoryError):
        app._park([box.repo / name for name in files])
    assert box.tree() == before


@LOCKS
@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_a_plugin_is_not_registered_outside_the_scanned_folders(review, kind, files):
    """The settings of the user are a link to a folder that this run does not scan."""
    box = review(files)
    (box.outside / "settings.json").write_text("{}\n")
    (box.cfg / "settings.json").symlink_to(box.outside / "settings.json")
    before = box.tree()
    with pytest.raises(OSError, match="outside the scanned folders"):
        box.to_plugin(kind)
    assert box.tree() == before
    assert not box.restore


@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_a_read_only_registry_file_stops_a_plugin_before_the_moves(review, kind, files):
    """Red on base: the items had left the repository, and no session loaded the plugin that held them."""
    box = review(files)
    settings = box.cfg / "settings.json"
    settings.write_text('{"model": "opus"}\n')
    settings.chmod(0o444)
    before = box.tree()
    with pytest.raises(PermissionError, match=r"settings\.json"):
        box.to_plugin(kind)
    assert box.tree() == before
    assert not box.restore


@LOCKS
@pytest.mark.parametrize("locked", [".claude/skills/kit-1", ".claude/skills"])
def test_a_read_only_folder_stops_a_move_before_it_starts(review, locked):
    """Red on base: a family split between two places, or a copy emptied without any undo."""
    box = review(skills("kit"))
    (proposal,) = box.proposals("skill-family")
    (box.repo / locked).chmod(0o555)
    before = box.tree()
    try:
        with pytest.raises(PermissionError):
            box.apply(proposal)
        with pytest.raises(PermissionError):
            box.remove(box.claude / "skills" / "kit-1")
        assert box.tree() == before
        assert not box.restore
    finally:
        (box.repo / locked).chmod(0o755)


def test_no_undo_no_move(review):
    """Red on base: the first item had moved when the undo script turned out to be impossible to write."""
    box = review(family("fam"))
    box.trash.parent.parent.mkdir(parents=True)
    box.trash.parent.write_text("a file is in the way of the session folder\n")
    before = box.tree()
    with pytest.raises(OSError, match="trash"):
        box.to_plugin("generated")
    assert box.tree() == before
    assert not box.restore


def test_a_name_that_is_not_utf8_empties_no_registry_file(review):
    """Red on a417123: the items had moved, and the catalogue of the user was empty."""
    stem = os.fsdecode(b"caf\xe9")
    box = review({f".claude/skills/{stem}-{i}/SKILL.md": item(f"kit-{i}") for i in range(3)})
    catalogue = box.cfg / MARKETPLACE
    catalogue.parent.mkdir(parents=True)
    catalogue.write_text('{"name": "personal", "plugins": [{"name": "my-tools"}]}\n')
    before = box.tree()
    with pytest.raises(OSError, match=r"plugin\.json|marketplace\.json"):
        box.to_plugin("skill-family")
    assert box.tree() == before


def test_a_text_that_can_not_be_written_empties_no_file(review):
    box = review({"CLAUDE.md": "x\n"})
    path = box.repo / "CLAUDE.md"
    with pytest.raises(OSError, match="UTF-8"):
        box.module._apply_proposal_edits({path: ("x\n", "\udce9\n")}, box.restore)
    app = box.module._tui_app()
    app.restore = box.restore
    with pytest.raises(OSError, match="UTF-8"):
        app._write_text(path, "\udce9\n", old="x\n")
    assert path.read_text() == "x\n"


BLOCKED = {
    "a plain file": lambda skills: skills.write_text("the link of a clone without links\n"),
    "a dead link": lambda skills: (skills.mkdir(), (skills / "deploy").symlink_to("../../submodule/deploy")),
    "a loop": lambda skills: (skills.mkdir(), (skills / "deploy").symlink_to("deploy")),
    "a dead file link": lambda skills: (
        (skills / "deploy").mkdir(parents=True),
        (skills / "deploy" / "SKILL.md").symlink_to("../../../moved.md"),
    ),
    "a read-only folder": lambda skills: skills.mkdir(mode=0o555),
}


@pytest.mark.parametrize(
    "block", [pytest.param(b, marks=[LOCKS] if "read-only" in k else [], id=k) for k, b in BLOCKED.items()]
)
def test_a_procedure_stays_where_it_is_when_its_skill_can_not_be_written(review, block):
    """Red on base: CLAUDE.md said 'Follow the /deploy skill.' and the steps were nowhere."""
    box = review({"CLAUDE.md": procedure()})
    (proposal,) = box.proposals("procedure-to-skill")
    block(box.claude / "skills")
    before = box.tree()
    with pytest.raises(OSError):
        box.apply(proposal)
    assert box.tree() == before
    assert not box.restore


# ---- nothing replaced, nothing lost


PLUGIN_NAMES = {"agent-pack": "pack", "skill-family": "kit-skills", "generated": "fam"}
TAKEN = {
    "folder": ("local-marketplace/plugins/{0}/skills/mine/SKILL.md", "---\nname: mine\n---\nMine\n"),
    "catalogue": (MARKETPLACE, '{{"plugins": [{{"name": "{0}", "source": "https://example.com/{0}.git"}}]}}\n'),
    "enabled": ("settings.json", '{{"enabledPlugins": {{"{0}@personal": true}}}}\n'),
}


@pytest.mark.parametrize(("place", "content"), TAKEN.values(), ids=TAKEN)
@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_the_items_of_a_repository_never_join_a_plugin_that_exists(review, kind, files, place, content):
    """Red on base: where the user had enabled that plugin, the items were loaded in every project."""
    box, name = review(files), PLUGIN_NAMES[kind]
    path = box.cfg / place.format(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.format(name))
    before = box.files()
    said = box.to_plugin(kind)
    plugins = box.cfg / "local-marketplace" / "plugins"
    assert f"'{name}-2@personal'" in said
    assert len(list((plugins / f"{name}-2").rglob("*.md"))) == 3
    assert [p for p in (plugins / name).rglob("*") if p.is_file()] == ([path] if place == TAKEN["folder"][0] else [])
    assert box.undo() == 0
    assert box.files() == before


def test_two_packs_of_one_plugin_name_become_two_plugins(review):
    box = review(pack("my-pack", "a0", "a1", "a2") | pack("my pack", "b0", "b1", "b2"))
    for proposal in box.proposals("agent-pack"):
        box.apply(proposal)
    plugins = box.cfg / "local-marketplace" / "plugins"
    held = {folder.name: sorted(path.name[0] for path in folder.glob("agents/*.md")) for folder in plugins.iterdir()}
    assert sorted(held) == ["my-pack", "my-pack-2"]
    assert sorted(held.values()) == [["a"] * 3, ["b"] * 3]


def test_a_family_of_commands_stays_loadable(review):
    """A plugin loads flat files from commands/; its skills/ holds one folder per skill."""
    box = review({f".claude/commands/do-{i}.md": item(f"do-{i}") for i in range(3)})
    box.to_plugin("generated")
    plugin = box.cfg / "local-marketplace" / "plugins" / "fam"
    assert sorted(p.name for p in plugin.glob("commands/*.md")) == ["do-0.md", "do-1.md", "do-2.md"]


def test_a_pack_that_lost_an_agent_meanwhile_stays_in_place(review):
    kind, files = PLUGINS[0].values
    box = review(files)
    (proposal,) = box.proposals(kind)
    proposal["files"][-1].unlink()  # an earlier action of the same review took it away
    before = box.files()
    with pytest.raises(FileNotFoundError):
        box.apply(proposal)
    assert box.files() == before
    assert not box.restore


@pytest.mark.parametrize(
    ("name", "content"),
    [
        *(("settings.json", content) for content in UNUSABLE.values()),
        ("settings.json", b'{"extraKnownMarketplaces": []}\n'),
        *((MARKETPLACE, content) for content in UNUSABLE.values()),
        (MARKETPLACE, b'{"plugins": {}}\n'),
        (MARKETPLACE, b'{"plugins": ["mine"]}\n'),
    ],
)
def test_an_unusable_registry_file_stops_a_plugin_before_the_moves(review, name, content):
    kind, files = PLUGINS[0].values
    box = review(files)
    path = box.cfg / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    before = box.files()
    with pytest.raises(OSError, match=path.name):
        box.to_plugin(kind)
    assert box.files() == before
    assert not box.restore


@pytest.mark.parametrize("saved", UNUSABLE.values(), ids=UNUSABLE)
def test_the_model_question_keeps_the_rules_saved_meanwhile(review, saved, capsys):
    """Red on base: the whole file became {"model": "sonnet"}, without one deny rule."""
    box = review({"README.md": "x\n"})
    settings = box.cfg / "settings.json"
    settings.write_text('{"model": "opus"}\n')

    def reply(prompt):
        if "/model" not in prompt:
            return ""
        settings.write_bytes(saved)  # the user saves the file while the question waits
        return "o"

    app = box.session(reply=reply, user_scope=True)
    assert settings.read_bytes() == saved
    assert app.done == {"failed actions": 1}
    assert re.search(r"Action failed: .*settings\.json", capsys.readouterr().out)


def test_a_whole_emoji_in_the_settings_is_no_obstacle(review):
    box = review(PLUGINS[0].values[1])
    (box.cfg / "settings.json").write_text('{"note": "\\ud83d\\ude00"}\n')
    box.to_plugin("agent-pack")
    assert '"note": "\U0001f600"' in (box.cfg / "settings.json").read_text()


def test_a_file_that_became_unreadable_is_not_written_over(review):
    box = review({"CLAUDE.md": "x\n"})
    path = box.repo / "CLAUDE.md"
    path.write_bytes(b"caf\xe9\n")
    with pytest.raises(OSError, match="can not be read"):
        box.module._apply_proposal_edits({path: ("", "new\n")}, box.restore)
    app = box.module._tui_app()
    app.restore = box.restore
    with pytest.raises(OSError, match="can not be read"):
        app._write_text(path, "new\n", old="")
    assert path.read_bytes() == b"caf\xe9\n"


def test_a_command_never_replaces_the_skill_of_an_earlier_action(review):
    box = review({"CLAUDE.md": procedure(), ".claude/commands/deploy.md": "COMMAND\n"})
    (command,) = box.proposals("command-to-skill")
    (box.claude / "commands" / "deploy.md").rename(box.outside / "deploy.md")
    box.apply(*box.proposals("procedure-to-skill"))
    (box.outside / "deploy.md").rename(box.claude / "commands" / "deploy.md")
    with pytest.raises(FileExistsError):
        box.apply(command)
    assert "GUIDE step 5" in box.text()
    assert (box.claude / "commands" / "deploy.md").read_text() == "COMMAND\n"


def test_a_split_keeps_every_section_and_the_existing_references(review):
    titles = {"INTRO": "Intro", "FIRST": "Example", "SECOND": "Example", "LAST": "Notes"}
    body = "".join(f"\n## {title}\n" + f"{word} line\n" * 180 for word, title in titles.items())
    skill = ".claude/skills/s/SKILL.md"
    box = review({skill: item("s") + body, ".claude/skills/s/references/notes.md": "MY OWN NOTES\n"})
    before = box.files()
    (proposal,) = box.proposals("split-skill")
    box.apply(proposal)
    assert [w for w in (*titles, "MY OWN NOTES") if w not in box.text()] == []
    linked = re.findall(r"\]\((references/[^)]+)\)", (box.repo / skill).read_text())
    assert len(set(linked)) == len(linked) >= 3
    assert all((box.repo / skill).parent.joinpath(ref).is_file() for ref in linked)
    box.undo()
    assert box.files() == before


def test_a_procedure_leaves_the_other_sections_of_its_title(review):
    text = f"# P\n\n## Steps\n\n1. SHORT\n\n## Steps\n\n{steps('EARLY')}\n## Steps\n\n{steps('LATER')}"
    box = review({"CLAUDE.md": text})
    first, second = box.proposals("procedure-to-skill")
    box.apply(first)
    with pytest.raises(FileExistsError):
        box.apply(second)
    assert "EARLY step 5" in (box.claude / "skills" / "steps" / "SKILL.md").read_text()
    left = (box.repo / "CLAUDE.md").read_text()
    assert "SHORT" in left and "LATER step 5" in left and "EARLY" not in left


def test_a_pack_is_not_parked_over_an_older_copy(review):
    box = review(pack("pack", "a0", "a1", "a2") | {".claude/parked/agents/pack/a1.md": "Older copy\n"})
    before = box.files()
    app = box.session("", "k")
    assert box.files() == before
    assert app.done["failed actions"] == 1


@pytest.mark.parametrize("first", [0, 1], ids=["parent first", "nested first"])
def test_a_pack_and_the_pack_inside_it_are_both_parked(review, first):
    """Red on a417123: the folder of the first one stood in the way of the second one."""
    box = review(pack("agency", "l0", "l1", "l2") | pack("agency/backend", "b0", "b1", "b2", "b3"))
    before = box.tree()
    app = box.module._tui_app()
    app.roots, app.restore, app.done = [box.claude], box.restore, {}
    packs = sorted(box.proposals("agent-pack"), key=lambda p: len(p["path"].parts), reverse=bool(first))
    for proposal in packs:
        app._proposal_action(proposal, "k")
    assert app.done == {"packs mis de côté": 2}
    assert not (box.claude / "agents" / "agency").exists()
    parked = box.claude / "parked" / "agents" / "agency"
    assert sorted(p.name for p in parked.rglob("*.md")) == [
        "b0.md",
        "b1.md",
        "b2.md",
        "b3.md",
        "l0.md",
        "l1.md",
        "l2.md",
    ]
    assert box.undo() == 0
    assert box.tree() == before


def test_agents_of_one_name_all_get_a_place_in_the_plugin(review):
    """Red on base: one of the three was lost."""
    files = {f".claude/agents/big/{sub}/team/lead.md": item("lead", body=f"Lead {sub}") for sub in "abc"}
    box = review(files)
    box.module._to_plugin(
        [box.repo / name for name in files],
        folder="agents",
        name="big",
        desc="",
        policy=box.policy,
        restore=box.restore,
    )
    agents = box.cfg / "local-marketplace" / "plugins" / "big" / "agents"
    assert sorted(p.name for p in agents.iterdir()) == ["lead-2.md", "lead.md", "team-lead.md"]
    assert all(f"Lead {sub} of lead" in box.text() for sub in "abc")


@pytest.mark.parametrize("link", ["agent", "inner"])
def test_a_plugin_does_not_take_a_link_that_would_lead_nowhere(review, link):
    """Red on base: the plugin was announced, and none of its items opened."""
    box = review({"shared/fam.md": item("fam"), "shared/references/a.md": "A\n"})
    items = [box.claude / "agents" / f"fam-{i}.md" for i in range(3)]
    if link == "inner":
        items = [box.claude / "skills" / f"fam-{i}" for i in range(3)]
    for place in items:
        place.parent.mkdir(exist_ok=True)
        if link == "agent":
            place.symlink_to("../../shared/fam.md")
        else:
            place.mkdir()
            (place / "SKILL.md").write_text(item(place.name))
            (place / "own.md").symlink_to("SKILL.md")
            (place / "references").symlink_to("../../../shared/references", target_is_directory=True)
    before = box.tree()
    with pytest.raises(OSError, match="relative link"):
        box.to_plugin("generated")
    assert box.tree() == before


def test_a_plugin_takes_absolute_links_and_links_that_stay_inside_an_item(review):
    box = review({"shared/fam.md": item("fam")} | skills("kit"))
    kit = [box.claude / "skills" / f"kit-{i}" for i in range(3)]
    for place in kit:
        (place / "copy.md").symlink_to("SKILL.md")
    (box.claude / "agents").mkdir()
    fam = [box.claude / "agents" / f"fam-{i}.md" for i in range(3)]
    for place in fam:
        place.symlink_to(box.repo / "shared" / "fam.md")
    for folder, items in (("skills", kit), ("agents", fam)):
        box.module._to_plugin(items, folder=folder, name="my", desc="", policy=box.policy, restore=box.restore)
    plugins = box.cfg / "local-marketplace" / "plugins"
    assert all((plugins / "my" / "skills" / place.name / "copy.md").is_file() for place in kit)
    assert all((plugins / "my-2" / "agents" / place.name).is_file() for place in fam)


def test_a_refused_family_does_not_end_the_review(review):
    others = family("kit", "Checks daily database backups before storage migration of")
    box = review(family("fam") | others | {".claude/parked/agents/fam-1.md": "Older copy\n"})
    app = box.session("", "k", "k")
    assert sorted(p.name for p in box.claude.glob("agents/*.md")) == ["fam-0.md", "fam-1.md", "fam-2.md"]
    assert (box.claude / "parked" / "agents" / "kit-1.md").is_file()
    assert (box.claude / "parked" / "agents" / "fam-1.md").read_text() == "Older copy\n"
    assert (app.done["failed actions"], app.done["familles mises de côté"]) == (1, 1)


def test_a_marketplace_name_that_leads_elsewhere_is_refused(review):
    """The user has a marketplace of that name in another folder: the plugin would never be found."""
    box = review(skills("kit"))
    known = {"extraKnownMarketplaces": {"personal": {"source": {"source": "directory", "path": str(box.outside)}}}}
    (box.cfg / "settings.json").write_text(json.dumps(known))
    before = box.tree()
    with pytest.raises(OSError, match="leads elsewhere"):
        box.to_plugin("skill-family")
    assert box.tree() == before


@LOCKS
def test_a_link_into_a_read_only_folder_is_refused_before_the_first_change(review):
    """The link leads nowhere yet: its target is what the write makes."""
    box = review({"CLAUDE.md": procedure("Release"), "locked/README.md": "x\n"})
    place = box.claude / "skills" / "release" / "SKILL.md"
    place.parent.mkdir(parents=True)
    place.symlink_to(box.repo / "locked" / "SKILL.md")
    (box.repo / "locked").chmod(0o555)
    before = box.tree()
    try:
        with pytest.raises(PermissionError, match="read-only"):
            ReviewWriter(box.module.ensure_in_scope, box.restore).write({place: ("", "new\n")})
        assert box.tree() == before
        assert not box.restore
    finally:
        (box.repo / "locked").chmod(0o755)
