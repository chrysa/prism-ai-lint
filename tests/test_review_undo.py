"""restore.sh and --restore: they give back exactly what the session changed, and touch nothing that came later."""

from __future__ import annotations

import errno
import os
import shutil
import tempfile
from pathlib import Path

import pytest
from review_box import LOCKS, PLUGINS, item, pack, procedure, skills, steps


@pytest.mark.parametrize(("kind", "files"), PLUGINS)
def test_undo_of_a_plugin_gives_back_the_items_and_the_settings(review, kind, files):
    box = review(files)
    (box.cfg / "settings.json").write_text('{"model": "sonnet"}\n')
    before = box.tree()
    box.to_plugin(kind)
    assert "extraKnownMarketplaces" in (box.cfg / "settings.json").read_text()
    assert box.undo() == 0
    assert box.tree() == before


ONE_NEW_SKILL = {
    "command": ("command-to-skill", {".claude/commands/deploy.md": "Deploy it\n"}),
    "procedure": ("procedure-to-skill", {"CLAUDE.md": procedure()}),
    "split": (
        "split-skill",
        {".claude/skills/guide/SKILL.md": item("guide") + "".join(f"\n## T{i}\n" + "line\n" * 180 for i in range(4))},
    ),
}


@pytest.mark.parametrize(("kind", "files"), ONE_NEW_SKILL.values(), ids=ONE_NEW_SKILL)
def test_undo_leaves_no_empty_folder(review, kind, files):
    box = review(files)
    before = box.tree()
    box.apply(*box.proposals(kind))
    assert box.tree() != before
    assert box.undo() == 0
    assert box.tree() == before


def test_undo_gives_back_a_file_changed_twice(review):
    text = f"# P\n\n## Release\n\n{steps('RELEASE')}\n## Rollback\n\n{steps('ROLLBACK')}"
    box = review({"CLAUDE.md": text})
    before = box.tree()
    for proposal in box.proposals("procedure-to-skill"):
        box.apply(proposal)
    assert len(box.files()) == 3
    assert box.undo() == 0
    assert box.tree() == before


def test_undo_gives_a_private_folder_back_as_it_was(review):
    box = review(pack("pack", "a0", "a1") | pack("pack/sub", "b0", "b1", "b2"))
    (box.claude / "agents" / "pack").chmod(0o700)
    (box.claude / "agents" / "pack" / "sub").chmod(0o750)
    before = box.tree()
    for proposal in box.proposals("agent-pack"):
        box.apply(proposal)
    assert not (box.claude / "agents" / "pack" / "sub").exists()
    assert box.undo() == 0
    assert box.tree() == before


def test_undo_keeps_a_link_whose_target_the_session_created(review):
    """Red on a417123: the settings link of the user (dotfiles) was removed, and its new target stayed."""
    box = review(PLUGINS[0].values[1] | {"dot/README.md": "x\n"})
    (box.cfg / "settings.json").symlink_to(box.repo / "dot" / "settings.json")
    before = box.tree()
    box.to_plugin("agent-pack")
    assert (box.repo / "dot" / "settings.json").is_file()
    assert box.undo() == 0
    assert box.tree() == before


def test_undo_works_from_another_folder(review, monkeypatch):
    box = review(skills("kit"))
    before = box.tree()
    monkeypatch.chdir(box.repo)
    box.remove(Path(".claude/skills/kit-1"))
    assert box.undo(cwd=box.outside) == 0
    assert box.tree() == before


# ---- what changed since the session is left alone


def test_undo_does_not_replace_what_the_user_wrote_since(review, capfd):
    """Red on base: a folder went into the new one of its name, and a file replaced the new one."""
    box = review(skills("kit") | {".claude/commands/deploy.md": "Deploy it\n"})
    box.remove(box.claude / "skills" / "kit-0")
    box.apply(*box.proposals("command-to-skill"))
    for path in (box.claude / "skills" / "kit-0" / "SKILL.md", box.claude / "commands" / "deploy.md"):
        path.parent.mkdir(exist_ok=True)
        path.write_text("Written since\n")
    before = box.tree()
    assert box.undo() == 1
    assert box.tree() == before
    assert capfd.readouterr().err.count("left alone: ") == 2


@pytest.mark.parametrize("place", ["skills", "skills/kit-1"])
@pytest.mark.parametrize("how", ["script", "option"])
def test_undo_does_not_follow_a_link_that_appeared_since(review, place, how):
    """Red on base: a pull that replaced the folder by a link sent the files of the repository behind it."""
    box = review(skills("kit"))
    box.remove(box.claude / "skills" / "kit-1")
    shutil.rmtree(box.claude / place, ignore_errors=True)
    (box.claude / place).symlink_to(box.outside, target_is_directory=True)
    assert (box.undo() if how == "script" else box.module.restore_trash(str(box.trash))) == 1
    assert list(box.outside.iterdir()) == []
    assert len(list(box.trash.rglob("SKILL.md"))) == 1


def test_undo_keeps_the_text_of_the_files_edited_since(review, capfd):
    """Red on base: days of work on CLAUDE.md or on the new skill were gone without a word."""
    box = review({"CLAUDE.md": procedure()})
    before = box.tree()
    box.apply(*box.proposals("procedure-to-skill"))
    edited = [box.repo / "CLAUDE.md", box.claude / "skills" / "deploy" / "SKILL.md"]
    for path in edited:
        path.write_text(f"{path.name} edited since\n")
    assert box.undo() == 0
    assert box.tree() == before
    kept = sorted(path.read_text() for path in box.trash.glob("undone-*"))
    assert kept == ["CLAUDE.md edited since\n", "SKILL.md edited since\n"]
    said = capfd.readouterr().err
    assert all(f"{path}: " in said for path in edited)


def test_restore_ignores_the_texts_that_an_undo_kept(review):
    box = review({"CLAUDE.md": procedure()})
    box.apply(*box.proposals("procedure-to-skill"))
    box.undo()
    before = box.tree()
    assert list(box.trash.glob("undone-*"))
    assert box.module.restore_trash(str(box.trash)) == 0
    assert box.tree() == before


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_undo_of_a_change_does_not_wait_for_a_pipe(review):
    """What stands at the place of a changed or a new file is not a file any more: nothing to read there."""
    box = review({"CLAUDE.md": procedure()})
    box.apply(*box.proposals("procedure-to-skill"))
    places = [box.repo / "CLAUDE.md", box.claude / "skills" / "deploy" / "SKILL.md"]
    for path in places:
        path.unlink()
        os.mkfifo(path)
    assert box.undo() == 1
    assert all(path.is_fifo() for path in places)


def test_undo_does_not_take_an_item_from_behind_a_link(review):
    """The place where the item went was replaced by a link: what is there now is not that item."""
    box = review(skills("kit"))
    box.to_plugin("skill-family")
    plugins = box.cfg / "local-marketplace" / "plugins"
    plugins.rename(box.outside / "plugins")
    plugins.symlink_to(box.outside / "plugins", target_is_directory=True)
    before = box.snapshot(box.outside)
    assert box.undo() == 1
    assert box.snapshot(box.outside) == before


def test_the_messages_of_an_undo_hold_no_terminal_escape(review, capfd):
    box = review({".claude/skills/a\x1b[2J\x9b2J/SKILL.md": item("a")})
    (skill,) = (box.claude / "skills").iterdir()
    box.remove(skill)
    skill.mkdir()
    assert box.undo() == 1
    said = capfd.readouterr().err
    assert "left alone: " in said
    assert not {"\x1b", "\x9b"} & set(said)


def test_undo_of_a_change_does_not_follow_a_link_that_appeared_since(review):
    box = review({"CLAUDE.md": procedure()})
    box.apply(*box.proposals("procedure-to-skill"))
    (box.repo / "CLAUDE.md").unlink()
    (box.repo / "CLAUDE.md").symlink_to(box.outside / "CLAUDE.md")
    (box.outside / "CLAUDE.md").write_text("Not of the repository\n")
    assert box.undo() == 1
    assert (box.outside / "CLAUDE.md").read_text() == "Not of the repository\n"


@LOCKS
def test_undo_goes_on_after_a_failure_and_says_so(review):
    """Red on base: the exit code was the one of the last command only."""
    box = review(skills("kit"))
    settings = box.cfg / "settings.json"
    settings.write_text('{"model": "sonnet"}\n')
    box.to_plugin("skill-family")
    settings.chmod(0o444)
    assert box.undo() == 1
    assert len(list(box.claude.glob("skills/kit-*/SKILL.md"))) == 3


def test_a_session_that_was_undone_can_be_undone_again(review):
    box = review(skills("kit") | {"CLAUDE.md": procedure()})
    before = box.tree()
    box.remove(box.claude / "skills" / "kit-1")
    box.apply(*box.proposals("procedure-to-skill"))
    assert box.undo() == 0
    kept = sorted(box.trash.glob("undone-*"))
    assert box.undo() == 0
    assert box.tree() == before
    assert sorted(box.trash.glob("undone-*")) == kept


# ---- the steps of an undo know each other


def test_a_second_undo_keeps_what_the_first_one_gave_back(review):
    """Red on 0d976b4: it took the original skill for the one that the review had made in its place."""
    original = {".claude/skills/release/SKILL.md": item("release"), ".claude/skills/release/notes.md": "N\n"}
    box = review(original | {"CLAUDE.md": procedure("Release")})
    before = box.tree()
    box.remove(box.claude / "skills" / "release")
    box.apply(*box.proposals("procedure-to-skill"))
    assert [box.undo(), box.undo()] == [0, 0]
    assert box.tree() == before


@LOCKS
def test_an_undo_goes_on_once_what_stopped_it_is_repaired(review):
    """Red on 0d976b4: the run after the repair removed the original skill."""
    box = review({".claude/skills/release/SKILL.md": item("release"), "CLAUDE.md": procedure("Release")})
    before = box.tree()
    box.remove(box.claude / "skills" / "release")
    box.apply(*box.proposals("procedure-to-skill"))
    box.repo.joinpath("CLAUDE.md").chmod(0o444)
    assert box.undo() == 1
    box.repo.joinpath("CLAUDE.md").chmod(0o644)
    assert box.undo() == 0
    assert box.tree() == before


def test_a_skill_stays_while_the_text_that_it_took_over_is_not_back(review, capfd):
    """Red on 0d976b4: the instruction file named a skill that the undo had removed."""
    box = review({"CLAUDE.md": procedure("Release")})
    box.apply(*box.proposals("procedure-to-skill"))
    box.repo.joinpath("CLAUDE.md").rename(box.repo / "AGENTS.md")
    box.repo.joinpath("CLAUDE.md").symlink_to("AGENTS.md")
    assert box.undo() == 1
    skill = box.claude / "skills" / "release" / "SKILL.md"
    assert "GUIDE step 5" in skill.read_text()
    assert f"left alone: {skill}" in capfd.readouterr().err


def test_undo_of_an_older_change_does_not_go_into_a_new_item(review):
    """Red on 0d976b4: the skill that the user wrote since was replaced by the text of the removed one."""
    box = review(skills("kit"))
    skill = box.claude / "skills" / "kit-1" / "SKILL.md"
    box.module._apply_proposal_edits({skill: (skill.read_text(), item("kit-1", "Shorter"))}, box.restore)
    box.remove(skill.parent)
    skill.parent.mkdir()
    skill.write_text("MINE\n")
    assert box.undo() == 1
    assert skill.read_text() == "MINE\n"
    assert not list(box.trash.glob("undone-*"))


@LOCKS
def test_undo_says_when_a_new_file_could_not_be_removed(review):
    """Red on 0d976b4: the exit code was 0."""
    box = review({"CLAUDE.md": procedure("Release")})
    box.apply(*box.proposals("procedure-to-skill"))
    folder = box.claude / "skills" / "release"
    folder.chmod(0o555)
    assert box.undo() == 1
    folder.chmod(0o755)
    assert (folder / "SKILL.md").is_file()
    assert box.undo() == 0
    assert not folder.exists()


# ---- a move that stops


def test_an_undo_for_a_move_that_never_happened_does_nothing(review, monkeypatch):
    """The undo is on disk before the move: it must not touch an item that did not move."""
    box = review(skills("kit"))
    before = box.tree()

    def broken(source, destination):
        raise OSError(errno.EIO, "disk error")

    monkeypatch.setattr(shutil, "move", broken)
    with pytest.raises(OSError, match="disk error"):
        box.remove(box.claude / "skills" / "kit-1")
    assert len(box.restore) == 1
    assert box.undo() == 0
    assert box.tree() == before


@LOCKS
def test_a_folder_that_can_not_be_emptied_does_not_go_to_another_disk(review):
    """Red on base: SKILL.md was gone, the locked folder stayed, and no undo named them."""
    box = review(skills("kit"))
    shared_memory = Path("/dev/shm")
    if not shared_memory.is_dir() or shared_memory.stat().st_dev == box.repo.stat().st_dev:
        pytest.skip("needs a second file system")
    locked = box.claude / "skills" / "kit-1" / "references"
    locked.mkdir()
    (locked / "a.md").write_text("A\n")
    locked.chmod(0o555)
    before = box.tree()
    try:
        with tempfile.TemporaryDirectory(dir=shared_memory) as other_disk:
            with pytest.raises(PermissionError, match="references"):
                box.module._trash(box.claude / "skills" / "kit-1", Path(other_disk) / "trash", box.restore)
            assert os.listdir(other_disk) == []
        assert box.tree() == before
        assert not box.restore
    finally:
        locked.chmod(0o755)


def test_the_session_folder_is_private(review):
    """It holds copies of files that may be private (D-051)."""
    box = review(skills("kit"))
    box.remove(box.claude / "skills" / "kit-1")
    assert box.trash.stat().st_mode & 0o777 == 0o700


# ---- --restore


def test_restore_does_not_replace_a_link_that_leads_nowhere(review):
    box = review(skills("kit"))
    box.remove(box.claude / "skills" / "kit-1")
    (box.claude / "skills" / "kit-1").mkdir()
    link = box.claude / "skills" / "kit-1" / "SKILL.md"
    link.symlink_to("gone.md")
    box.module.restore_trash(str(box.trash))
    assert link.readlink() == Path("gone.md")
    assert len(list(box.trash.rglob("SKILL.md"))) == 1


def test_restore_makes_no_link_to_itself(review, capsys):
    """Red on a417123: a session of an older version holds a removed link under the path of its target."""
    box = review({"README.md": "x\n"})
    target = box.repo / "shared" / "foo"
    stored = box.trash / str(target).lstrip("/")
    stored.parent.mkdir(parents=True)
    stored.symlink_to(target)
    assert box.module.restore_trash(str(box.trash)) == 1
    assert not os.path.lexists(target)
    assert "1 échec" in capsys.readouterr().out


def test_restore_prints_no_terminal_escape(review, capsys):
    box = review({f".claude/skills/a\x1b[2J{i}/SKILL.md": item("a") for i in range(3)})
    for i in range(3):
        box.remove(box.claude / "skills" / f"a\x1b[2J{i}")
    (box.claude / "skills" / "a\x1b[2J0").mkdir()
    (box.claude / "skills" / "a\x1b[2J0" / "SKILL.md").write_text("x\n")
    (box.claude / "skills" / "a\x1b[2J1").symlink_to(box.outside, target_is_directory=True)
    assert box.module.restore_trash(str(box.trash)) == 1
    said = capsys.readouterr().out
    assert said.count("a?[2J") == 3
    assert "\x1b" not in said


def test_restore_says_when_a_part_failed(review):
    box = review(skills("kit"))
    for name in ("kit-0", "kit-1"):
        box.remove(box.claude / "skills" / name)
    (box.claude / "skills" / "kit-0").symlink_to(box.outside, target_is_directory=True)
    assert box.module.restore_trash(str(box.trash)) == 1
    assert (box.claude / "skills" / "kit-1" / "SKILL.md").is_file()
    assert list(box.outside.iterdir()) == []


def test_the_script_has_nothing_left_to_do_after_restore(review):
    """Red on 0d976b4: an empty folder stayed in the trash, and the script took it for the item."""
    box = review(skills("kit"))
    (box.claude / "skills" / "kit-1" / "assets").mkdir()
    before = box.tree()
    box.remove(box.claude / "skills" / "kit-1")
    assert box.module.restore_trash(str(box.trash)) == 0
    assert box.tree() == before
    assert box.undo() == 0
    assert box.tree() == before


def test_restore_says_when_a_place_holds_something_else(review, capsys):
    """Red on 0d976b4: the exit code was 0, as for an item that is back."""
    box = review(skills("kit"))
    box.remove(box.claude / "skills" / "kit-1")
    (box.claude / "skills" / "kit-1").mkdir()
    (box.claude / "skills" / "kit-1" / "SKILL.md").write_text("MINE\n")
    assert box.module.restore_trash(str(box.trash)) == 1
    assert (box.claude / "skills" / "kit-1" / "SKILL.md").read_text() == "MINE\n"
    assert len(list(box.trash.rglob("SKILL.md"))) == 1
    assert "1 échec" in capsys.readouterr().out


# ---- what stands in the way of an undo


@LOCKS
def test_a_move_waits_for_the_change_made_inside_the_item_since(review, capfd):
    """Back at its place, the item would leave the later change without the file that it is about."""
    box = review(skills("kit"))
    before = box.files()
    box.to_plugin("skill-family")
    (skill,) = box.cfg.glob("local-marketplace/plugins/*/skills/kit-1/SKILL.md")
    box.module._apply_proposal_edits({skill: (skill.read_text(), item("kit-1", "Shorter"))}, box.restore)
    skill.chmod(0o444)
    assert box.undo() == 1
    assert skill.is_file()
    assert "until a later change" in capfd.readouterr().err
    skill.chmod(0o644)
    assert box.undo() == 0
    assert box.files() == before


def test_undo_makes_and_removes_no_folder_behind_a_link(review):
    """The folder above was replaced by a link since."""
    box = review({"x.md": "x\n"})
    behind, link = box.outside / "behind", box.repo / "link"
    (behind / "made").mkdir(parents=True)
    box.restore.make_again(link / "again", 0o755)
    box.restore.remove_new(box.repo / "absent.md", [link / "made"])
    link.symlink_to(behind, target_is_directory=True)
    assert box.undo() == 1
    assert [path.name for path in behind.iterdir()] == ["made"]


@LOCKS
def test_a_file_that_can_not_be_read_does_not_go_to_another_disk(review):
    """The copy would stop in the middle."""
    box = review(skills("kit"))
    shared_memory = Path("/dev/shm")
    if not shared_memory.is_dir() or shared_memory.stat().st_dev == box.repo.stat().st_dev:
        pytest.skip("needs a second file system")
    locked = box.claude / "skills" / "kit-1" / "data.bin"
    locked.write_text("x")
    locked.chmod(0)
    with tempfile.TemporaryDirectory(dir=shared_memory) as other_disk:
        with pytest.raises(PermissionError, match="can not be read"):
            box.module._trash(box.claude / "skills" / "kit-1", Path(other_disk) / "trash", box.restore)
        assert os.listdir(other_disk) == []
    assert not box.restore
