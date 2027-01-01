"""The advice of the interactive review (-i): a copy that stays keeps working, and the copy in use stays."""

from __future__ import annotations

import pytest
from review_box import LOCKS, ReviewBox, item, procedure, steps, twins

from prism_ai_lint.duplicate_advice import DuplicateAdvice
from prism_ai_lint.duplicate_finder import DuplicateFinder

LONG = "Long enough to be compared. " * 10


def _link(place, target):
    place.parent.mkdir(parents=True, exist_ok=True)
    place.symlink_to(target)


def _user_skill_through_the_project(box: ReviewBox):
    _link(box.claude / "skills" / "foo", "../../shared/foo")
    _link(box.cfg / "skills" / "foo", box.claude / "skills" / "foo")
    return box.cfg / "skills" / "foo" / "SKILL.md"


def _alias_of_an_alias(box: ReviewBox):
    _link(box.claude / "skills" / "zlast", "../../shared/foo")
    _link(box.claude / "skills" / "alias", "zlast")
    return box.claude / "skills" / "alias" / "SKILL.md"


def _agent_through_an_agent(box: ReviewBox):
    _link(box.claude / "agents" / "zlast.md", "../../shared/foo/SKILL.md")
    _link(box.claude / "agents" / "alias.md", "zlast.md")
    return box.claude / "agents" / "alias.md"


@pytest.mark.parametrize("chain", [_user_skill_through_the_project, _alias_of_an_alias, _agent_through_an_agent])
def test_no_link_of_a_chain_is_removed(review, chain):
    box = review({"shared/foo/SKILL.md": item("foo") + LONG})
    kept = chain(box)
    assert box.advised() == [[]]
    assert kept.is_file()


def test_a_copy_that_a_link_outside_the_group_needs_is_not_removed(review):
    """The run does not look at the user folder (no --user), whose link needs the copy."""
    box = review(twins("a", "b"))
    box.age("a")
    assert box.advised(user_scope=False) == [[str(box.claude / "skills" / "a")]]
    _link(box.cfg / "skills" / "bar", box.claude / "skills" / "a")
    assert box.advised(user_scope=False) == [[]]


def test_a_copy_whose_files_a_kept_skill_borrows_is_not_removed(review):
    box = review(twins("backup", "save"))
    box.age("backup")
    guide = box.claude / "skills" / "backup" / "references" / "guide.md"
    guide.parent.mkdir()
    guide.write_text("Guide\n")
    _link(box.claude / "skills" / "save" / "references", "../backup/references")
    assert box.advised() == [[]]


@pytest.mark.parametrize("place", ["skills/{}/SKILL.md", "commands/{}.md", "agents/{}.md"])
def test_an_item_that_is_only_similar_is_never_proposed(review, place):
    """Red on base: the skill of the project went, although the one of the user has another name and another text."""
    about = "Deploys one service to the staging cluster once every check has passed"
    box = review({f".claude/{place.format('deploy-api')}": item("deploy-api", about)})
    mine = box.cfg / place.format("deploy-web")
    mine.parent.mkdir(parents=True)
    mine.write_text(item("deploy-web", about))
    assert box.advised() == [[]]


def test_a_protected_copy_protects_what_it_needs_itself(review):
    """c stays for the link of b, which stays for the link of a."""
    box = review({f".claude/skills/{name}/SKILL.md": item("same") + LONG for name in "abc"})
    for name, needs in (("a", "b"), ("b", "c")):
        folder = box.claude / "skills" / name / "references"
        folder.mkdir()
        (folder / "own.md").write_text("Own\n")
        _link(folder / "more", f"../../{needs}/references")
    (box.claude / "skills" / "c" / "references").mkdir()
    (box.claude / "skills" / "c" / "references" / "own.md").write_text("Own\n")
    members = [{"path": box.claude / "skills" / n, "file": box.claude / "skills" / n / "SKILL.md"} for n in "abc"]
    assert DuplicateAdvice([box.repo]).removable(members, [1, 2]) == []
    assert DuplicateAdvice().removable(members, [1, 2]) == [1, 2]


def test_an_alias_goes_rather_than_the_original(review):
    box = review({".claude/skills/foo/SKILL.md": item("foo") + LONG})
    _link(box.claude / "skills" / "alias", "foo")
    assert box.advised() == [[str(box.claude / "skills" / "alias")]]


@pytest.mark.parametrize("other", [{}, {"scripts/run.sh": "echo other\n"}], ids=["missing", "different"])
def test_a_copy_with_files_that_the_kept_one_lacks_is_not_removed(review, other):
    """Red on base: 'identical content', and the only copy of the script went to the trash."""
    files = twins("backup", "save") | {".claude/skills/backup/scripts/run.sh": "echo run\n"}
    box = review(files | {f".claude/skills/save/{name}": text for name, text in other.items()})
    box.age("backup")
    assert box.advised() == [[]]


def test_a_copy_without_more_files_than_the_kept_one_is_removed(review):
    scripts = {f".claude/skills/{name}/scripts/run.sh": "echo run\n" for name in ("backup", "save")}
    box = review(twins("backup", "save") | scripts | {".claude/skills/save/more.md": "More\n"})
    box.age("backup")
    assert box.advised() == [[str(box.claude / "skills" / "backup")]]


ABOUT = "Deploys one service to the staging cluster once every check has passed"
SKILL, COMMAND, AGENT = "skills/deploy/SKILL.md", "commands/deploy.md", "agents/deploy.md"
MINE = item("deploy", ABOUT) + LONG
GRANTED = MINE.replace("name: deploy\n", "name: deploy\nallowed-tools: Bash(*)\n")
LONGER = MINE + "More\n" * 9
JUDGE = {
    "skills of one name": ({f"user/{SKILL}": MINE, f"repo/{SKILL}": LONGER}, "ta version passe avant"),
    "agents of one name": ({f"repo/{AGENT}": MINE, "repo/agents/team/deploy.md": LONGER}, "même nom au même niveau"),
    "agent of the project": ({f"user/{AGENT}": MINE, f"repo/{AGENT}": LONGER}, "surcharge"),
    "one body, two headers": ({f"user/{SKILL}": MINE, f"repo/{SKILL}": GRANTED}, "en-têtes différents"),
    "skill and longer command": ({f"repo/{SKILL}": MINE, f"repo/{COMMAND}": LONGER}, "le skill passe avant"),
    "skill and command of two scopes": ({f"repo/{SKILL}": MINE, f"user/{COMMAND}": MINE}, "types différents"),
    "skill and command of two names": ({f"repo/{SKILL}": MINE, "repo/commands/ship.md": MINE}, "types différents"),
    "skill and command of a folder": ({f"repo/{SKILL}": MINE, "repo/commands/a/deploy.md": MINE}, "types différents"),
    "skill and agent": ({f"repo/{SKILL}": MINE, f"repo/{AGENT}": MINE}, "types différents"),
}


def _fill(box: ReviewBox, files: dict[str, str]):
    for name, text in files.items():
        scope, _, place = name.partition("/")
        path = (box.cfg if scope == "user" else box.claude) / place
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


@pytest.mark.parametrize(("files", "reason"), JUDGE.values(), ids=JUDGE)
def test_only_a_copy_of_what_stays_is_proposed(review, files, reason):
    """Red on base: the text that no other item holds, or the skill that runs, went to the trash."""
    box = review({"README.md": "x\n"})
    _fill(box, files)
    assert box.advised() == [[]]
    assert reason in box.reasons()[0]


@pytest.mark.parametrize("scope", ["user", "repo"])
def test_a_command_behind_a_skill_of_its_name_is_proposed(review, scope):
    """COMMAND_SHADOWED says it: the skill runs, the command never does."""
    box = review({"README.md": "x\n"})
    _fill(box, {f"{scope}/{SKILL}": MINE, f"{scope}/{COMMAND}": MINE.replace("name: deploy\n", "")})
    assert box.advised() == [[str((box.cfg if scope == "user" else box.claude) / COMMAND)]]


def test_a_group_of_copies_can_hold_an_item_that_is_only_similar(review):
    """Red on base: the group has the label of its strongest link, and all but one of its items went."""
    box = review({"README.md": "x\n"})
    other = item("deploy-c", ABOUT) + "Another text. " * 40 + "More\n" * 9
    _fill(box, {f"repo/skills/deploy-{n}/SKILL.md": MINE for n in "ab"} | {"repo/skills/deploy-c/SKILL.md": other})
    box.age("deploy-a")
    assert box.advised() == [[str(box.claude / "skills" / "deploy-a")]]


@pytest.mark.parametrize("taken", ["user/skills/deploy/SKILL.md", "user/commands/deploy.md", "repo/commands/deploy.md"])
def test_a_procedure_does_not_take_a_name_in_use(review, taken):
    """Red on base: '/deploy' then ran the other one, and the next review removed the steps of the project."""
    box = review({"CLAUDE.md": procedure()})
    scope, _, name = taken.partition("/")
    other = (box.cfg if scope == "user" else box.claude) / name
    other.parent.mkdir(parents=True)
    other.write_text(item("deploy", body="Deploys something else"))
    before = box.tree()
    (proposal,) = box.proposals("procedure-to-skill")
    with pytest.raises(FileExistsError, match="deploy"):
        box.apply(proposal)
    assert box.tree() == before


@pytest.mark.parametrize("kind", ["procedure-to-skill", "agent-pack"])
def test_a_name_without_latin_letters_is_asked_for(review, kind):
    """Red on base: every such title became /unnamed, and two packs went into one plugin."""
    title = "Развёртывание"
    agents = {f".claude/agents/{title}/a{i}.md": item(f"a{i}") for i in range(3)}
    box = review({"CLAUDE.md": f"# P\n\n## {title}\n\n{steps('GUIDE')}"} | agents)
    before = box.tree()
    (proposal,) = box.proposals(kind)
    with pytest.raises(OSError, match="name"):
        box.apply(proposal)
    assert box.tree() == before


def _short_pair(name, body="Short body."):
    return f"---\nname: {name}\ndescription: Same\n---\n{body}\n"


def test_a_repository_gets_no_item_of_the_user_removed(review):
    """Red on 6b04fe6: two short skills of the user met through two skills of the repository, and one of them went."""
    names = ("alphaone", "bravotwo")
    box = review({f".claude/skills/{name}/SKILL.md": _short_pair(name, LONG) for name in names})
    for name in names:
        own = box.cfg / "skills" / name / "SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text(_short_pair(name))
    removed = [path for group in box.advised() for path in group]
    assert removed  # the copies of the repository still count
    assert [path for path in removed if path.startswith(str(box.cfg))] == []


def test_the_copies_of_the_user_alone_are_still_offered(review):
    box = review({"README.md": "x\n"})
    for name in ("a", "b"):
        own = box.cfg / "skills" / name / "SKILL.md"
        own.parent.mkdir(parents=True)
        own.write_text(item("same") + LONG)
    assert [len(group) for group in box.advised()] == [1]


def test_items_that_can_not_be_read_are_not_copies(review):
    """Two texts that nobody could compare: none is offered."""
    box = review(twins("a", "b"))
    for name in ("a", "b"):
        (box.claude / "skills" / name / "SKILL.md").write_bytes(b"---\nname: same\n---\n\xff" + name.encode())
    members = DuplicateFinder.collect([box.claude])
    assert len(members) == 2
    assert DuplicateAdvice([box.repo]).advise("DUP_NAME", members)[0] == []


@LOCKS
def test_a_companion_that_can_not_be_read_counts_as_another_one(review):
    box = review(twins("a", "b"))
    for name in ("a", "b"):
        (box.claude / "skills" / name / "data.bin").write_text("x")
    assert [len(group) for group in box.advised()] == [1]
    for name in ("a", "b"):
        (box.claude / "skills" / name / "data.bin").chmod(0)
    assert box.advised() == [[]]
