"""Interactive review (-i): an action stays inside the scanned folders (SEC-01), replaces and loses nothing,
and restore.sh gives the files back. Red on 00a9055."""

from __future__ import annotations

import os
import re
import subprocess

import pytest

from prism_ai_lint.duplicate_finder import DuplicateFinder
from prism_ai_lint.restore_log import RestoreLog

OUTSIDE = "outside the scanned folders"
MARKETPLACE = "local-marketplace/.claude-plugin/marketplace.json"
DENY = b'"permissions": {"deny": ["Read(./.env)"]}'
UNUSABLE = {
    "trailing comma": b"{" + DENY + b", }\n",
    "not UTF-8": b'{"note": "caf\xe9", ' + DENY + b"}\n",
    "not an object": b"[{" + DENY + b"}]\n",
}


def item(name, about="Item"):
    return f"---\nname: {name}\ndescription: {about} {name}\n---\nBody of {name}\n"


def family(stem, about="Reviews the weekly release notes of the platform team for"):
    return {f".claude/agents/{stem}-{i}.md": item(f"{stem}-{i}", about) for i in range(3)}


def steps(word):
    return "\n".join(f"{i}. {word} step {i}" for i in range(1, 20)) + "\n"


PLUGINS = [
    pytest.param("agent-pack", {f".claude/agents/pack/a{i}.md": item(f"a{i}") for i in range(3)}, id="agent-pack"),
    pytest.param("skill-family", {f".claude/skills/kit-{i}/SKILL.md": item(f"kit-{i}") for i in range(3)}, id="skills"),
    pytest.param("generated", family("fam"), id="generated"),
]


class ReviewBox:
    """One scanned repository, the actions of a review session on it, and the undo script of that session."""

    def __init__(self, module, box, monkeypatch, files):
        self.module, self.monkeypatch, self.snapshot = module, monkeypatch, box.snapshot
        self.cfg, self.outside = box.cfg, box.outside
        self.repo = box.make_repo(files)
        self.claude = self.repo / ".claude"
        self.claude.mkdir(exist_ok=True)
        monkeypatch.setattr(module.state, "write_roots", (self.repo, box.cfg))
        self.policy = module.load_policy(None, [self.repo])
        self.trash = box.home / ".cache" / "prism-ai-lint" / "trash" / "session"
        self.restore = RestoreLog(self.trash / "restore.sh")

    def proposals(self, kind):
        found = self.module.compute_proposals([self.claude], [self.repo], self.policy)
        return [p for p in found if p["kind"] == kind]

    def apply(self, proposal):
        return self.module.apply_proposal(proposal, self.policy, self.restore, self.trash)

    def to_plugin(self, kind):
        if kind == "generated":
            members = DuplicateFinder.collect([self.claude, self.cfg])
            return self.module._family_to_plugin(members, "fam", self.policy, self.restore)
        (proposal,) = self.proposals(kind)
        return self.apply(proposal)

    def session(self, *replies, reply=None, user_scope=False):
        """A real -i session: its prompts get these replies in turn, or what reply(prompt) returns."""
        queue = iter(replies)
        self.monkeypatch.setattr("builtins.input", reply or (lambda prompt="": next(queue)))
        self.monkeypatch.setattr(self.module.sys.stdin, "isatty", lambda: True)
        app = self.module._tui_app()
        app.run(self.module.Report(), [self.repo], self.policy, user_scope)
        return app

    def undo(self):
        subprocess.run(["sh", str(self.restore.script)], check=True)

    def files(self):
        return self.snapshot(self.repo) | {f"user/{k}": v for k, v in self.snapshot(self.cfg).items()}

    def text(self):
        return b"\n".join(self.files().values()).decode()


@pytest.fixture
def review(linter_module, sec_box, monkeypatch):
    def build(files):
        return ReviewBox(linter_module, sec_box, monkeypatch, files)

    return build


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
    assert box.restore == []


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


# ---- nothing replaced, nothing lost


def test_a_plugin_keeps_the_item_it_already_holds(review):
    box = review(family("fam"))
    held = box.cfg / "local-marketplace" / "plugins" / "fam" / "agents" / "fam-0.md"
    held.parent.mkdir(parents=True)
    held.write_text("Kept from an earlier session\n")
    box.to_plugin("generated")
    assert held.read_text() == "Kept from an earlier session\n"
    assert "Body of fam-0" in box.text()


def test_a_plugin_keeps_the_manifest_it_already_has(review):
    box = review(family("fam"))
    manifest = box.cfg / "local-marketplace" / "plugins" / "fam" / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"name": "fam", "version": "2.0.0", "hooks": "./hooks.json"}\n')
    box.to_plugin("generated")
    assert manifest.read_text() == '{"name": "fam", "version": "2.0.0", "hooks": "./hooks.json"}\n'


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
    assert box.restore == []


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
    assert box.restore == []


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
    assert app.done == {"skipped actions": 1}
    assert "settings.json is not a readable JSON object" in capsys.readouterr().out


def test_a_file_that_became_unreadable_is_not_written_over(review):
    box = review({"CLAUDE.md": "x\n"})
    path = box.repo / "CLAUDE.md"
    path.write_bytes(b"caf\xe9\n")
    with pytest.raises(OSError, match="can not be read"):
        box.module._apply_proposal_edits({path: ("", "new\n")}, box.restore)
    with pytest.raises(OSError, match="can not be read"):
        box.module._tui_app()._write_text(path, "new\n", old="")
    assert path.read_bytes() == b"caf\xe9\n"


def test_a_command_never_replaces_the_skill_of_an_earlier_action(review):
    box = review({"CLAUDE.md": f"# P\n\n## Deploy\n\n{steps('GUIDE')}", ".claude/commands/deploy.md": "COMMAND\n"})
    (procedure,), (command,) = box.proposals("procedure-to-skill"), box.proposals("command-to-skill")
    box.apply(procedure)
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


def test_a_pack_is_not_parked_inside_an_older_copy(review):
    box = review(PLUGINS[0].values[1])
    (box.claude / "parked" / "agents" / "pack").mkdir(parents=True)
    before = box.files()
    app = box.session("", "k")
    assert box.files() == before
    assert app.done["failed actions"] == 1


def test_a_refused_family_does_not_end_the_review(review):
    others = family("kit", "Checks daily database backups before storage migration of")
    box = review(family("fam") | others | {".claude/parked/agents/fam-1.md": "Older copy\n"})
    app = box.session("", "k", "k")
    assert sorted(p.name for p in box.claude.glob("agents/*.md")) == ["fam-0.md", "fam-1.md", "fam-2.md"]
    assert (box.claude / "parked" / "agents" / "kit-1.md").is_file()
    assert (box.claude / "parked" / "agents" / "fam-1.md").read_text() == "Older copy\n"
    assert (app.done["failed actions"], app.done["familles mises de côté"]) == (1, 1)


def test_the_advice_never_removes_what_a_kept_link_points_to(review):
    box = review({".claude/skills/foo/SKILL.md": item("foo")})
    (box.cfg / "skills").mkdir()
    (box.cfg / "skills" / "foo").symlink_to(box.claude / "skills" / "foo", target_is_directory=True)
    ((why, members),) = DuplicateFinder.in_sessions([box.cfg], [box.claude])
    assert box.module.advice(why, members)[0] == []


def test_the_advice_removes_an_alias_rather_than_the_original(review):
    box = review({".claude/skills/foo/SKILL.md": item("foo") + "Long enough to be compared. " * 10})
    (box.claude / "skills" / "alias").symlink_to("foo", target_is_directory=True)
    ((why, members),) = DuplicateFinder.in_sessions([], [box.claude])
    assert why == "DUP_EXACT"
    assert [members[i]["path"].name for i in box.module.advice(why, members)[0]] == ["alias"]


# ---- the undo script


@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_undo_of_a_plugin_gives_back_the_items_and_the_settings(review, kind, files):
    box = review(files)
    (box.cfg / "settings.json").write_text('{"model": "sonnet"}\n')
    before = box.files()
    box.to_plugin(kind)
    assert "extraKnownMarketplaces" in (box.cfg / "settings.json").read_text()
    box.undo()
    assert box.files() == before


def test_undo_gives_back_a_file_changed_twice(review):
    text = f"# P\n\n## Release\n\n{steps('RELEASE')}\n## Rollback\n\n{steps('ROLLBACK')}"
    box = review({"CLAUDE.md": text})
    before = box.files()
    for proposal in box.proposals("procedure-to-skill"):
        box.apply(proposal)
    assert len(box.files()) == len(before) + 2
    box.undo()
    assert box.files() == before


def test_undo_of_a_command_leaves_no_empty_skill_folder(review):
    box = review({".claude/commands/deploy.md": "Deploy it\n"})
    box.apply(*box.proposals("command-to-skill"))
    box.undo()
    assert (box.claude / "commands" / "deploy.md").read_text() == "Deploy it\n"
    assert not (box.claude / "skills" / "deploy").exists()
