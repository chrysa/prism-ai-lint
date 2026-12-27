"""Reference groups are sourced and dated, and their age is reported past the policy threshold."""

from __future__ import annotations

import copy
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from prism_ai_lint import _reference as ref
from prism_ai_lint.reference_freshness import ReferenceFreshness
from prism_ai_lint.report import Report

ROOT = Path(__file__).resolve().parent.parent
# Constants that are not a copy of a documentation page: dates, base URLs, our own patterns and templates.
NOT_DOCUMENTED = re.compile(
    r".*(SNAPSHOT|_DOCS|_HOOK|_SKELETON|_GITIGNORE|_GITIGNORE_HEADER|_TYPOS|_RE|_PATTERNS|_NEGATION|_SIGNATURE)$"
    r"|SHELL_META|ABS_ROOTS|REFERENCE_SOURCES|.*GUIDELINES.*"
)


def _policy(days):
    return {"freshness": {"max_age_days": days}}


@pytest.mark.parametrize("name", sorted(ref.REFERENCE_SOURCES))
def test_group_has_a_source_a_date_and_existing_constants(name):
    source, observed, constants = ref.REFERENCE_SOURCES[name]
    assert source.startswith("https://")
    assert dt.date.fromisoformat(observed).isoformat() == observed
    assert constants and all(hasattr(ref, c) for c in constants)


def test_every_documented_constant_belongs_to_one_group():
    grouped = [c for _s, _o, constants in ref.REFERENCE_SOURCES.values() for c in constants]
    assert len(grouped) == len(set(grouped))
    public = {n for n in vars(ref) if n.isupper() and not n.startswith("_") and not NOT_DOCUMENTED.fullmatch(n)}
    assert public == set(grouped)


def test_stale_groups_are_reported_only_past_the_threshold():
    first = dt.date.fromisoformat(ReferenceFreshness.oldest())
    rep = Report()
    ReferenceFreshness.check(_policy(120), rep, first + dt.timedelta(days=120))
    assert rep.findings == []
    ReferenceFreshness.check(_policy(120), rep, first + dt.timedelta(days=121))
    assert [(f.level, f.code) for f in rep.findings] == [("info", "REFERENCE_STALE")]
    assert first.isoformat() in rep.findings[0].message


@pytest.mark.parametrize("days", [0, -1, "120", True, None])
def test_an_unusable_threshold_turns_the_check_off(days):
    rep = Report()
    ReferenceFreshness.check(_policy(days), rep, dt.date(2100, 1, 1))
    assert rep.findings == []


@pytest.mark.parametrize("epoch", ["", "tomorrow", "9" * 40, "-5"])
def test_invalid_source_date_epoch_falls_back_to_the_clock(monkeypatch, epoch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", epoch)
    assert abs((ReferenceFreshness.today() - dt.datetime.now(dt.UTC).date()).days) <= 1


def test_json_and_dump_expose_the_dates(sec_box):
    repo = sec_box.make_repo({"AGENTS.md": "# x\n"})
    flags = ("--no-cli", "--no-history", "--no-update-check")
    data = json.loads(sec_box.run(str(repo), "--format", "json", *flags).stdout)
    assert data["reference_observed"] == ReferenceFreshness.oldest()
    groups = json.loads(sec_box.run("--dump-reference").stdout)["groups"]
    assert groups["models"]["source"] == ref.MODELS_DOCS


def test_maintainer_script_lists_every_group_oldest_first():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "reference_ages.py")], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    dates = [line.split()[2] for line in out]
    assert len(out) == len(ref.REFERENCE_SOURCES)
    assert dates == sorted(dates)


@pytest.mark.parametrize("key", ["forceLoginMethod", "forceLoginOrgUUID"])
def test_login_restrictions_in_project_settings_are_kept(linter_module, tmp_path, key):
    """The reference lets any settings file set them: removing one would loosen the project."""
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({key: "claudeai"}) + "\n", encoding="utf-8")
    rep = Report()
    policy = copy.deepcopy(linter_module.DEFAULT_POLICY)
    linter_module.check_settings(settings, tmp_path, "project", policy, rep)
    assert "SETTINGS_DEAD_KEY" not in {f.code for f in rep.findings}
    assert key in (rep.current(settings) or "")
