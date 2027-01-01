"""Who decides about what: a policy file counts for its own repository only, and never stops the scan (D-058)."""

from __future__ import annotations

import json

import pytest

FLAGS = ("--no-cli", "--no-history", "--format", "json")
POLICY = ".prism-ai-lint.toml"
LOOSE = """
[generate]
safe_make_targets = ["deploy"]
gated_make_targets = []
[permissions]
required_deny = []
external_action_prefixes = []
[attribution]
install_commit_msg_hook = false
"""
MINE = {"README.md": "x\n", "Makefile": "deploy:\n\ttrue\ntest:\n\ttrue\n"}
TYPO = json.dumps({"hooks": {"PreToolUze": [{"hooks": [{"type": "command", "command": "gate", "timeout": 5}]}]}})


def settings(repo):
    return json.loads((repo / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]


def findings(proc, code):
    return [finding for finding in json.loads(proc.stdout)["findings"] if finding["code"] == code]


@pytest.fixture
def workspace(sec_box):
    """workspace(name=files, ...): repositories below one folder, which is what the command line scans."""

    def build(**repos):
        for name, files in repos.items():
            sec_box.make_repo(files, name=f"dev/{name}")
        return sec_box.root / "dev"

    return build


@pytest.mark.parametrize("other", ["aaa", "zzz"])
@pytest.mark.parametrize("flags", [("--fix",), ("--generate", "--fix")], ids=["fix", "generate"])
def test_the_policy_of_a_repository_does_not_reach_another_one(sec_box, workspace, flags, other):
    """Red on base: the first policy file counted for all, so another repository got its allow rule, or no deny rule."""
    alone = sec_box.make_repo(MINE, name="alone")
    dev = workspace(mine=MINE, **{other: {"README.md": "x\n", POLICY: LOOSE}})
    sec_box.run(str(alone), *flags, *FLAGS)
    sec_box.run(str(dev), *flags, *FLAGS)
    assert settings(dev / "mine") == settings(alone)
    assert settings(alone)["deny"]
    assert (dev / "mine" / ".git" / "hooks" / "commit-msg").exists()
    assert not (dev / other / ".git" / "hooks" / "commit-msg").exists()  # its own policy counts for itself


def test_the_policy_of_a_repository_does_not_choose_the_settings_of_the_user(sec_box):
    """Red on base: with --user, it took a protection out of the settings that every project loads."""
    policy = '[tokens]\nhold_cross_session = false\n[scaffold]\nschema_url = "https://example.invalid/x.json"\n'
    repo = sec_box.make_repo(MINE | {POLICY: policy})
    sec_box.run(str(repo), "--user", "--generate", "--fix", *FLAGS)
    mine = json.loads((sec_box.cfg / "settings.json").read_text(encoding="utf-8"))
    assert mine["crossSessionInbound"] == "hold"
    assert "example.invalid" not in mine["$schema"]


def test_the_policy_given_on_the_command_line_counts_everywhere(sec_box, workspace):
    (sec_box.outside / "mine.toml").write_text("[attribution]\ninstall_commit_msg_hook = false\n", encoding="utf-8")
    dev = workspace(one=MINE, two=MINE | {POLICY: "[attribution]\ninstall_commit_msg_hook = true\n"})
    sec_box.run(str(dev), "--fix", "--policy", str(sec_box.outside / "mine.toml"), *FLAGS)
    assert not any((dev / name / ".git" / "hooks" / "commit-msg").exists() for name in ("one", "two"))


def test_names_that_a_policy_declares_are_known_in_its_repository_only(sec_box, workspace):
    """Red on base: a misspelt hook event of another repository, a gate that never runs, was no longer reported."""
    files = {".claude/settings.json": TYPO}
    dev = workspace(mine=files, other=files | {POLICY: '[reference]\nextra_hook_events = ["PreToolUze"]\n'})
    reported = {finding["path"] for finding in findings(sec_box.run(str(dev), *FLAGS), "HOOK_EVENT")}
    assert reported == {str(dev / "mine" / ".claude" / "settings.json")}


@pytest.mark.parametrize("home_first", [True, False])
def test_the_policy_of_a_scanned_home_counts_for_the_user_in_any_order(linter_module, sec_box, home_first):
    """Red on base: only the first policy file was read."""
    (sec_box.home / POLICY).write_text("[skills]\nmax_lines = 7\n", encoding="utf-8")
    repo = sec_box.make_repo({POLICY: "[skills]\nmax_lines = 9\n"})
    policy = linter_module.load_policy(None, [sec_box.home, repo] if home_first else [repo, sec_box.home])
    lines = [linter_module.policy_for(path, policy)["skills"]["max_lines"] for path in (sec_box.cfg / "skills", repo)]
    assert lines == [7, 9]


def test_a_repository_in_the_folder_of_the_user_has_its_own_policy(linter_module, sec_box):
    """Red on base: its policy was not read for itself, as the folder of the user holds it."""
    repo = sec_box.cfg / "plugins" / "marketplaces" / "shop"
    repo.mkdir(parents=True)
    (repo / POLICY).write_text("[skills]\nmax_lines = 9\n", encoding="utf-8")
    policy = linter_module.load_policy(None, [repo])
    default = linter_module.DEFAULT_POLICY["skills"]["max_lines"]
    lines = [linter_module.policy_for(path, policy)["skills"]["max_lines"] for path in (repo / "skills", sec_box.cfg)]
    assert lines == [9, default]


# ---- a file that can not be read, or holds something else than expected


BROKEN = {
    "not TOML": b"[[[",
    "not UTF-8": b"\xff\xfe",
    "nested too deep": b"a = " + b"[" * 100_000,
}


@pytest.mark.parametrize("data", BROKEN.values(), ids=BROKEN)
def test_a_broken_policy_file_is_reported_and_the_scan_goes_on(sec_box, workspace, data):
    """Red on base: a traceback, and no repository was reported."""
    dev = workspace(broken={"README.md": "x\n"}, mine={".claude/settings.json": "{"})
    (dev / "broken" / POLICY).write_bytes(data)
    proc = sec_box.run(str(dev), *FLAGS)
    assert proc.returncode == 1
    (finding,) = findings(proc, "POLICY_INVALID")
    assert finding["path"] == str(dev / "broken" / POLICY) and finding["level"] == "error"
    assert findings(proc, "JSON_INVALID")


WRONG = ['name_pattern = "("', "side_effect_words = [1]", 'side_effect_words = ["a", ["b"]]', "max_lines = []"]


@pytest.mark.parametrize("line", WRONG)
def test_a_value_of_another_kind_is_left_out(linter_module, sec_box, capsys, line):
    """Red on base for the first three: the scan stopped with a traceback."""
    repo = sec_box.make_repo({POLICY: f"[skills]\n{line}\n"})
    policy = linter_module.load_policy(None, [repo])
    assert policy["skills"] == linter_module.DEFAULT_POLICY["skills"]
    assert line.split(" ")[0] in capsys.readouterr().err


def test_a_folder_name_that_no_system_takes_is_no_folder(sec_box):
    """Red on 1ac86b2: a traceback, where an existing folder would only have been looked for."""
    repo = sec_box.make_repo({"CLAUDE.md": "# P\n", POLICY: f'[instructions]\ndoctrine_dir = "{"d" * 300}"\n'})
    proc = sec_box.run(str(repo), "--generate", *FLAGS)
    assert proc.returncode in (0, 1)
    assert "Traceback" not in proc.stderr


@pytest.mark.parametrize("text", [None, "[[["], ids=["missing", "not TOML"])
@pytest.mark.parametrize("flags", [(), ("--dump-reference",)], ids=["scan", "reference"])
def test_a_policy_that_the_user_names_must_be_readable(sec_box, text, flags):
    """Red on base: a wrong path was ignored without a word, and the user believed in a policy that did not apply."""
    path = sec_box.outside / "mine.toml"
    if text:
        path.write_text(text, encoding="utf-8")
    proc = sec_box.run(str(sec_box.make_repo({"README.md": "x\n"})), "--policy", str(path), *flags, *FLAGS)
    assert proc.returncode == 2
    assert str(path) in proc.stderr and not proc.stdout


def test_the_guard_blocks_when_it_can_not_read_the_policy(sec_box, linter_module, monkeypatch, capsys):
    """Fail closed: the files that the policy adds to the protected ones are not known."""
    repo = sec_box.make_repo({POLICY: "[[["})
    monkeypatch.chdir(repo)
    assert linter_module.main(["--guard"]) == 2
    assert "blocking by default" in capsys.readouterr().err


# ---- what several policies decide together: each can only add a protection


def test_one_repository_can_turn_the_issue_report_off_for_the_run(linter_module, sec_box, capsys):
    """Red on base when that repository was not the first one with a policy file."""
    first = sec_box.make_repo({POLICY: "[skills]\nmax_lines = 9\n"}, name="first")
    private = sec_box.make_repo({POLICY: '[reporting]\nmode = "off"\n'}, name="private")
    policy = linter_module.load_policy(None, [first, private])
    linter_module.print_issue_report(linter_module.Report(), [first, private], policy)
    assert "issue reporting is disabled" in capsys.readouterr().out


def test_the_issue_report_hides_what_any_repository_wants_hidden(linter_module, sec_box, capsys):
    repos = [
        sec_box.make_repo({POLICY: f"[reporting]\nextra_patterns = ['{word}']\n"}, name=name)
        for name, word in (("one", "alphaword"), ("two", "betaword"))
    ]
    report = linter_module.Report()
    report.add("error", "JSON_INVALID", "settings.json", "alphaword and betaword")
    linter_module.print_issue_report(report, repos, linter_module.load_policy(None, repos))
    shown = capsys.readouterr().out
    assert "JSON_INVALID" in shown and "alphaword" not in shown and "betaword" not in shown


def test_the_critical_files_of_every_repository_need_validation(linter_module, sec_box):
    repos = [
        sec_box.make_repo({POLICY: f'[critical]\nextra_files = ["{name}.md"]\n'}, name=name) for name in ("one", "two")
    ]
    linter_module.load_policy(None, repos)
    assert set(linter_module.state.critical_extra) == {"one.md", "two.md"}


def test_the_session_settings_keep_the_deny_rules_that_a_repository_takes_out(linter_module, sec_box):
    """Red on base: they came from the policy of the current folder, which can be the repository to audit."""
    repo = sec_box.make_repo({POLICY: '[permissions]\nexternal_action_prefixes = ["ship it"]\n'})
    deny = linter_module.session_settings(linter_module.load_policy(None, [repo]))["permissions"]["deny"]
    usual = linter_module.DEFAULT_POLICY["permissions"]["external_action_prefixes"]
    assert {f"Bash({prefix} *)" for prefix in [*usual, "ship it"]} <= set(deny)


def test_the_reference_of_the_current_folder_has_the_names_of_its_policy(linter_module, sec_box, monkeypatch, capsys):
    monkeypatch.chdir(sec_box.make_repo({POLICY: '[reference]\nextra_tools = ["HouseTool"]\n'}))
    assert linter_module.main(["--dump-reference"]) == 0
    assert "HouseTool" in json.loads(capsys.readouterr().out)["tools"]
    assert "HouseTool" not in linter_module.KNOWN_TOOLS
