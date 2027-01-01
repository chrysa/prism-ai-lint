"""Plugin names written under the local marketplace cannot escape it."""

from __future__ import annotations

import pytest

from prism_ai_lint.local_marketplace import LocalMarketplace


@pytest.mark.parametrize("name", ["../evil", "a/b", "/abs", "UPPER", "", "x" * 65, "-lead"])
def test_register_plugin_rejects_unsafe_names(linter_module, tmp_path, monkeypatch, name):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    policy = linter_module.load_policy(None, [tmp_path])
    with pytest.raises(ValueError):
        LocalMarketplace(policy).registration(name, "desc")
    assert not any(tmp_path.rglob("plugin.json"))


@pytest.mark.parametrize("length", [1, 62, 63, 64])
def test_a_taken_name_gives_a_free_one_that_is_valid(linter_module, tmp_path, monkeypatch, length):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    marketplace = LocalMarketplace(linter_module.load_policy(None, [tmp_path]))
    seen = set()
    for _ in range(12):
        name = marketplace.free_plugin("x" * length)
        assert name not in seen
        seen.add(name)
        marketplace.plugin_folder(name).mkdir(parents=True)
