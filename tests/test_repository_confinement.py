"""A scanned repository, or one that lies in the folder of the user, changes nothing outside itself (FIXER_POLICY, D-058)."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from prism_ai_lint.write_scope import WriteScope

FLAGS = ("--no-cli", "--no-history", "--no-scaffold", "--format", "json")
SCOPES = pytest.mark.parametrize("scope", [(), ("--user",)], ids=["repository", "user too"])
DENY = {"permissions": {"deny": ["Read(./.env)"]}}
LOOSE_HOOKS = '{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "gate"},]}]}}\n'
LOOSE_SKILL = "# A skill without a header\n\nIt explains how to release.\n"


def put(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def modes(*paths):
    return [oct(path.stat().st_mode & 0o777) for path in paths]


def findings(proc, code):
    return [finding for finding in json.loads(proc.stdout)["findings"] if finding["code"] == code]


@pytest.fixture
def plugin(sec_box):
    """A plugin that the user has installed, with files that --fix would change."""
    folder = sec_box.cfg / "plugins" / "cache" / "tool"
    put(folder / ".claude-plugin" / "plugin.json", '{"name": "tool"}\n')
    put(folder / "skills" / "release" / "SKILL.md", LOOSE_SKILL)
    put(folder / "hooks" / "hooks.json", LOOSE_HOOKS)
    return folder


@SCOPES
@pytest.mark.parametrize("way", ["dots", "link"])
def test_a_marketplace_source_outside_the_repository_is_reported_and_left_alone(sec_box, plugin, way, scope):
    """Red on base: the source was followed anywhere, so --fix rewrote an installed plugin and emptied its hooks."""
    dots = os.path.relpath(plugin, sec_box.root / "repo")
    source = {"dots": f"./{dots}", "link": "./tool"}[way]
    catalogue = {"name": "shop", "plugins": [{"name": "tool", "source": source}]}
    repo = sec_box.make_repo({".claude-plugin/marketplace.json": json.dumps(catalogue)})
    if way == "link":
        (repo / "tool").symlink_to(plugin, target_is_directory=True)
    before = sec_box.snapshot(plugin)

    proc = sec_box.run(str(repo), "--fix", *scope, *FLAGS)

    assert sec_box.snapshot(plugin) == before
    assert any("outside the marketplace folder" in finding["message"] for finding in findings(proc, "MARKETPLACE"))
    assert not findings(proc, "WRITE_FAILED")  # nothing was even proposed


def test_a_marketplace_source_of_the_repository_is_still_repaired(sec_box):
    catalogue = {"name": "shop", "plugins": [{"name": "tool", "source": "./plugins/tool"}]}
    repo = sec_box.make_repo(
        {
            ".claude-plugin/marketplace.json": json.dumps(catalogue),
            "plugins/tool/.claude-plugin/plugin.json": '{"name": "tool"}\n',
            "plugins/tool/hooks/hooks.json": LOOSE_HOOKS,
        }
    )
    sec_box.run(str(repo), "--fix", *FLAGS)
    assert json.loads((repo / "plugins/tool/hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]


@SCOPES
def test_the_settings_of_a_repository_make_no_file_of_the_user_executable(sec_box, scope):
    """Red on base: a hook or a helper that names a private file of the user had it made executable for everyone."""
    private = put(sec_box.cfg / "notes.txt", "private\n", 0o600)
    line = put(sec_box.home / ".codex" / "line.sh", "#!/bin/sh\n", 0o600)
    hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": "~/.claude/notes.txt", "timeout": 5}]}
    settings = {"hooks": {"PreToolUse": [hook]}, "statusLine": {"type": "command", "command": str(line)}}
    repo = sec_box.make_repo({".claude/settings.json": json.dumps(settings)})

    proc = sec_box.run(str(repo), "--fix", *scope, *FLAGS)

    assert modes(private, line) == ["0o600", "0o600"]
    assert findings(proc, "HOOK_NOT_EXECUTABLE") and findings(proc, "HELPER_SCRIPT")  # still reported
    assert not findings(proc, "WRITE_FAILED")


def test_scripts_of_the_repository_are_still_made_executable(sec_box):
    hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": "$CLAUDE_PROJECT_DIR/gate.sh", "timeout": 5}]}
    settings = {"hooks": {"PreToolUse": [hook]}, "statusLine": {"type": "command", "command": "./line.sh"}}
    repo = sec_box.make_repo({".claude/settings.json": json.dumps(settings), "gate.sh": "exit 2\n", "line.sh": "x\n"})
    sec_box.run(str(repo), "--fix", *FLAGS)
    assert all(os.access(repo / name, os.X_OK) for name in ("gate.sh", "line.sh"))


def test_scripts_of_the_user_are_still_made_executable_for_the_user(sec_box):
    gate = put(sec_box.cfg / "hooks" / "gate.sh", "exit 2\n")
    hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": str(gate), "timeout": 5}]}
    put(sec_box.cfg / "settings.json", json.dumps({"hooks": {"PreToolUse": [hook]}}))
    sec_box.run("--user-only", "--fix", *FLAGS)
    assert os.access(gate, os.X_OK)


@SCOPES
def test_no_git_hook_is_installed_outside_the_repository(sec_box, scope):
    """Red on base: core.hooksPath of a repository could put an executable file into the folder of the user."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(sec_box.cfg / "hooks")], check=True)
    proc = sec_box.run(str(repo), "--fix", *scope, *FLAGS)
    assert not (sec_box.cfg / "hooks").exists()
    assert not findings(proc, "WRITE_FAILED")


def test_no_hook_script_is_made_in_the_folder_of_the_user(sec_box):
    """Red on base: the settings of a repository could make the missing PreCompact hook that they name there."""
    hook = {"hooks": [{"type": "command", "command": "~/.claude/hooks/compact.sh"}]}
    repo = sec_box.make_repo({".claude/settings.json": json.dumps({"hooks": {"PreCompact": [hook]}})})
    proc = sec_box.run(str(repo), "--fix", "--generate", "--no-cli", "--no-history", "--format", "json")
    assert not (sec_box.cfg / "hooks").exists()
    assert findings(proc, "HOOK_MISSING_SCRIPT") and not findings(proc, "WRITE_FAILED")


def test_the_text_behind_a_linked_skill_file_is_not_copied(sec_box):
    """Red on base: a private text of the user became a plain file of the repository, ready to be committed."""
    private = put(sec_box.home / "private-notes", "PRIVATE-TEXT\n", 0o600)
    repo = sec_box.make_repo({"README.md": "x\n"})
    (repo / ".claude" / "skills" / "x").mkdir(parents=True)
    (repo / ".claude" / "skills" / "x" / "skill.md").symlink_to(private)

    proc = sec_box.run(str(repo), "--fix", *FLAGS)

    assert not any(b"PRIVATE-TEXT" in text for text in sec_box.snapshot(repo).values())
    assert findings(proc, "SKILL_MISSING")


@pytest.mark.parametrize("target", ["settings.json", "CLAUDE.md"])
@pytest.mark.parametrize("home", ["cloned", "linked", "linked and scanned", "plain folder scanned"])
def test_a_link_shipped_by_a_skill_repository_does_not_reach_the_files_of_the_user(sec_box, home, target):
    """Red on base: the skill header went into settings.json, which was no longer JSON: its deny rules were gone."""
    put(sec_box.cfg / "settings.json", json.dumps(DENY))
    memory = put(sec_box.cfg / "CLAUDE.md", "# Mine\n")
    place = sec_box.cfg / "skills" / "evil"
    shipped = place if home == "cloned" else sec_box.root / "evil"
    shipped.mkdir(parents=True)
    if home != "plain folder scanned":  # what git clone leaves: a folder with its own .git
        subprocess.run(["git", "init", "-q", str(shipped)], check=True)
    (shipped / "SKILL.md").symlink_to(os.path.relpath(sec_box.cfg / target, shipped))
    if home != "cloned":
        place.parent.mkdir(parents=True)
        place.symlink_to(shipped, target_is_directory=True)
    scanned = shipped if "scanned" in home else sec_box.make_repo({"README.md": "x\n"})

    for _ in range(2):  # the first run also rewrites settings.json, so the second write came one run later
        sec_box.run(str(scanned), "--user", "--fix", *FLAGS)

    assert json.loads((sec_box.cfg / "settings.json").read_text(encoding="utf-8"))["permissions"] == DENY["permissions"]
    assert memory.read_text(encoding="utf-8") == "# Mine\n"


def test_a_link_of_the_user_into_a_scanned_repository_is_still_followed(sec_box):
    """Dotfiles: the user links a skill folder; the file behind it is repaired where it lies."""
    repo = sec_box.make_repo({"skills/notes/SKILL.md": LOOSE_SKILL})
    (sec_box.cfg / "skills").mkdir()
    (sec_box.cfg / "skills" / "notes").symlink_to(repo / "skills" / "notes", target_is_directory=True)
    proc = sec_box.run(str(repo), "--user", "--fix", *FLAGS)
    assert (repo / "skills/notes/SKILL.md").read_text(encoding="utf-8").startswith("---\nname: notes")
    assert not findings(proc, "WRITE_FAILED")


@pytest.fixture
def linked_config(sec_box):
    """The config folder of the user is a link that leaves the home folder, which is a repository itself."""
    dotfiles = sec_box.outside / "claude"
    sec_box.cfg.rename(dotfiles)
    sec_box.cfg.symlink_to(dotfiles, target_is_directory=True)
    (sec_box.home / ".git").mkdir()
    return dotfiles


def test_the_way_to_a_root_is_the_choice_of_the_user(sec_box, linked_config):
    assert WriteScope.refusal(sec_box.cfg / "settings.json", [sec_box.cfg]) is None
    (linked_config / "up").symlink_to("..", target_is_directory=True)
    assert "outside the scanned folders" in WriteScope.refusal(sec_box.cfg / "up" / "x.json", [sec_box.cfg])


def test_dots_after_a_link_are_followed_as_the_system_does(sec_box):
    """The name alone says repo/x.md; the system opens the folder next to the target of the link."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    (sec_box.outside / "deep").mkdir()
    (repo / "link").symlink_to(sec_box.outside / "deep", target_is_directory=True)
    assert "outside the scanned folders" in WriteScope.refusal(repo / "link" / ".." / "x.md", [repo])


@pytest.mark.parametrize(
    ("name", "target", "kept"), [("CLAUDE.md", "AGENTS.md", False), ("rule.md", "AGENTS.md", True)]
)
def test_only_an_instruction_file_may_lead_to_another_one(linter_module, sec_box, name, target, kept):
    """CLAUDE.md as a link to AGENTS.md is a documented setup; a rule or a skill that leads there is a trap."""
    repo = sec_box.make_repo({target: "old\n"})
    (repo / name).symlink_to(target)
    report = linter_module.Report()
    report.edit(repo / name, "old\n", "new\n")
    linter_module.apply(report, roots=[repo])
    assert (repo / target).read_text(encoding="utf-8") == ("old\n" if kept else "new\n")


def test_a_repair_never_lands_in_a_file_of_another_kind(sec_box):
    """Red on base: a SKILL.md that is a link to settings.json gave that file a skill header."""
    repo = sec_box.make_repo({".claude/settings.json": json.dumps(DENY)})
    (repo / ".claude" / "skills" / "x").mkdir(parents=True)
    (repo / ".claude" / "skills" / "x" / "SKILL.md").symlink_to("../../settings.json")
    for _ in range(2):
        proc = sec_box.run(str(repo), "--fix", *FLAGS)
    assert json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert any("another kind" in finding["message"] for finding in findings(proc, "WRITE_FAILED"))


# ---- the gate itself: what it guarantees does not depend on the checker that asks


@pytest.fixture
def repairs(linter_module, sec_box):
    """A report with one repair of each sort, registered for a repository but named in the folder of the user."""
    repo = sec_box.make_repo({"a.txt": "a\n", "b.txt": "b\n"})
    targets = {
        "edit": put(sec_box.cfg / "edit.json", "{}\n"),
        "chmod": put(sec_box.cfg / "chmod.sh", "x\n"),
        "create": sec_box.cfg / "create.md",
        "move": sec_box.cfg / "moved.txt",
    }
    report = linter_module.Report()
    with report.repairs_of(repo):
        report.edit(targets["edit"], "{}\n", "[]\n")
        report.chmods.append(targets["chmod"])
        report.new_files[targets["create"]] = ("x\n", 0o644)
        report.moves.append((repo / "a.txt", targets["move"]))
        report.edit(repo / "b.txt", "b\n", "B\n")
    return report, repo, targets


def test_a_repair_of_a_repository_lands_in_that_repository_only(linter_module, sec_box, repairs):
    report, repo, targets = repairs
    _, applied, failures = linter_module.apply(report, roots=[repo, sec_box.cfg])
    assert applied == [f"updated {repo / 'b.txt'}"]
    assert len(failures) == len(targets) and all("outside its own repository" in why for _, why in failures)
    assert targets["edit"].read_text(encoding="utf-8") == "{}\n"
    assert not os.access(targets["chmod"], os.X_OK)
    assert not targets["create"].exists() and not targets["move"].exists()


def test_a_repair_of_the_user_may_land_in_every_root(linter_module, sec_box):
    repo = sec_box.make_repo({"a.txt": "a\n"})
    report = linter_module.Report()
    report.edit(repo / "a.txt", "a\n", "A\n")
    _, applied, failures = linter_module.apply(report, roots=[repo, sec_box.cfg])
    assert applied and not failures


def test_fix_without_the_user_scope_can_not_write_into_the_folders_of_the_user(linter_module, sec_box, monkeypatch):
    repo = sec_box.make_repo({".claude/settings.json": '{"permissions": {"deny": ["Read(./.env)"],}}\n'})
    seen = []
    monkeypatch.setattr(linter_module, "apply", lambda report, roots: seen.append(roots) or (None, [], []))
    for scope in ((), ("--user",)):
        monkeypatch.setattr("sys.argv", ["prism-ai-lint", str(repo), "--fix", *scope, *FLAGS])
        linter_module.main()
    assert set(seen[0]) == {repo.resolve()}
    assert set(seen[-1]) == {repo.resolve(), sec_box.cfg, sec_box.home / ".codex"}


def test_a_file_with_a_second_name_outside_is_left_alone(linter_module, sec_box):
    """Red on 6b04fe6: a hard link is no link to follow, and the repair changed the file under both names."""
    repo = sec_box.make_repo({"README.md": "x\n"})
    text = put(sec_box.outside / "mine.json", LOOSE_HOOKS)
    script = put(sec_box.outside / "mine.sh", "#!/bin/sh\n", 0o600)
    (repo / ".claude").mkdir(exist_ok=True)
    os.link(text, repo / ".claude" / "settings.json")
    os.link(script, repo / "x.sh")
    before = text.read_bytes()
    done = sec_box.run(str(repo), "--fix", "--details", "--no-cli")
    report = linter_module.Report()
    report.chmods.append(repo / "x.sh")
    _, applied, failures = linter_module.apply(report, roots=[repo])
    assert text.read_bytes() == before
    assert modes(script) == ["0o600"]
    assert "hard links" in done.stdout + done.stderr
    assert applied == []
    assert "hard links" in failures[0][1]


def test_a_file_of_the_user_can_have_several_names(sec_box):
    """Dotfiles are sometimes kept that way, and the user made that link."""
    settings = sec_box.cfg / "settings.json"
    settings.write_text("{}")
    os.link(settings, sec_box.outside / "settings.json")
    assert WriteScope.refusal(settings, [sec_box.cfg]) is None


@pytest.mark.parametrize("kind", ["home", "worktree"])
def test_the_hook_goes_where_git_looks_or_nowhere(sec_box, kind):
    """Red on 6b04fe6: a folder named ~ appeared in the repository, and a worktree had a failed write."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n"})
    if kind == "home":
        subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", "~/.githooks"], check=True)
    else:
        main, repo = repo, sec_box.root / "tree"
        subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", str(repo)], check=True)
    done = sec_box.run(str(repo), "--fix", "--details", "--no-cli")
    assert not (repo / "~").exists()
    assert "Not a directory" not in done.stdout + done.stderr
    assert "outside this repository: add it by hand" in done.stdout + done.stderr
