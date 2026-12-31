"""The local plugin marketplace that the interactive review fills (-i)."""

from __future__ import annotations

import re
from pathlib import Path

from prism_ai_lint._runtime import config_dir, dump_json
from prism_ai_lint.json_object_file import JsonObjectFile


class LocalMarketplace:
    """Where a generated plugin lives, and the edits that make Claude Code know it."""

    KEBAB = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")

    def __init__(self, policy: dict) -> None:
        # The policy may come from a scanned project: only a plain kebab-case name may reach the user's settings.
        name = str(policy["restructure"]["marketplace_name"])
        self.name = name if self.KEBAB.fullmatch(name) else "personal"
        self.folder = config_dir() / "local-marketplace"

    def plugin_folder(self, plugin: str) -> Path:
        # The name becomes a directory under the marketplace: never let it leave it.
        if not self.KEBAB.fullmatch(plugin):
            raise ValueError(f"invalid plugin name {plugin!r}: kebab-case, at most 64 characters")
        return self.folder / "plugins" / plugin

    def registration(self, plugin: str, description: str) -> dict[Path, tuple[str, str]]:
        """The (old, new) texts that register a plugin, without what an earlier session registered.
        Nothing is written: a refusal here comes before the caller moves an item."""
        manifest = self.plugin_folder(plugin) / ".claude-plugin" / "plugin.json"
        edits = self._catalogue(plugin, description) | self._user_settings()
        if not manifest.exists():
            edits[manifest] = ("", dump_json({"name": plugin, "version": "1.0.0", "description": description}))
        return edits

    def _catalogue(self, plugin: str, description: str) -> dict[Path, tuple[str, str]]:
        catalogue = JsonObjectFile(self.folder / ".claude-plugin" / "marketplace.json")
        catalogue.data.setdefault("name", self.name)
        catalogue.data.setdefault("owner", {"name": "local"})
        plugins = catalogue.data.setdefault("plugins", [])
        if not isinstance(plugins, list) or not all(isinstance(entry, dict) for entry in plugins):
            raise OSError(f"{catalogue.path}: 'plugins' is not a list of objects; repair it first")
        if any(entry.get("name") == plugin for entry in plugins):
            return {}
        plugins.append({"name": plugin, "source": f"./plugins/{plugin}", "description": description})
        return catalogue.edit()

    def _user_settings(self) -> dict[Path, tuple[str, str]]:
        settings = JsonObjectFile(config_dir() / "settings.json")
        known = settings.data.setdefault("extraKnownMarketplaces", {})
        if not isinstance(known, dict):
            raise OSError(f"{settings.path}: 'extraKnownMarketplaces' is not an object; repair it first")
        ours = {"source": {"source": "directory", "path": str(self.folder)}}
        if self.name in known:
            source = known[self.name].get("source") if isinstance(known[self.name], dict) else None
            path = source.get("path") if isinstance(source, dict) else None
            if not isinstance(path, str) or Path(path).expanduser().resolve() != self.folder.resolve():
                raise OSError(
                    f"{settings.path}: the marketplace {self.name!r} leads elsewhere than {self.folder}; "
                    "choose another [restructure] marketplace_name in your own policy file (--policy)"
                )
            return {}
        known[self.name] = ours
        return settings.edit()
