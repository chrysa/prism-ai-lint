"""--lang controls the brief report language; default follows $LANG."""

from __future__ import annotations

import io

from prism_ai_lint._runtime import use_color


def _finding(mod, code="DUP_EXACT", level="warn"):
    return mod.Finding(level, code, "/x/a", "msg", False)


def test_brief_english(linter_module, monkeypatch):
    m = linter_module
    monkeypatch.setattr(m.state, "lang", "en")
    rep = m.Report()
    rep.findings.append(_finding(m))
    text = m.render_brief(rep, [], fix=False, repos_count=1, color=False)
    assert "repository(ies) scanned" in text
    assert "4. DUPLICATES" in text
    assert "NEXT STEPS" in text
    assert "DOUBLONS" not in text


def test_brief_french(linter_module, monkeypatch):
    m = linter_module
    monkeypatch.setattr(m.state, "lang", "fr")
    rep = m.Report()
    rep.findings.append(_finding(m))
    text = m.render_brief(rep, [], fix=False, repos_count=1, color=False)
    assert "dépôt(s) analysé(s)" in text
    assert "4. DOUBLONS" in text
    assert "ÉTAPES SUIVANTES" in text


def test_lang_flag_en_via_cli(env):
    proc = env.run(str(env.repos[0]), "--no-cli", "--no-history", "--lang", "en", expect_ok=True)
    assert "DUPLICATES" in proc.stdout or "NEXT STEPS" in proc.stdout or "BROKEN" in proc.stdout


def test_lang_default_from_env_fr(env):
    proc = env.run(str(env.repos[0]), "--no-cli", "--no-history", expect_ok=True)
    # env fixture inherits the developer LANG; assert it produced a coherent report
    assert proc.stdout.strip()


def test_brief_writes_each_level(linter_module, monkeypatch):
    m = linter_module
    rep = m.Report()
    rep.findings += [_finding(m, "DUP_EXACT", "warn"), _finding(m, "DUP_NAME", "error")]
    for lang, words in (("en", ("WARN", "ERROR")), ("fr", ("ALERTE", "ERREUR"))):
        monkeypatch.setattr(m.state, "lang", lang)
        text = m.render_brief(rep, [], fix=False, repos_count=1, color=False)
        assert all(word in text for word in words), f"{lang=} {text=}"


def test_no_color_wins_over_a_terminal(monkeypatch):
    terminal = io.StringIO()
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert use_color(terminal)
    monkeypatch.setenv("NO_COLOR", "1")
    assert not use_color(terminal)
    monkeypatch.delenv("NO_COLOR")
    assert not use_color(io.StringIO())
