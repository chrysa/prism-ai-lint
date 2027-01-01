"""The local plugin marketplace that the interactive review fills (-i)."""

from __future__ import annotations

import itertools
import os
import re
from pathlib import Path

from prism_ai_lint._runtime import config_dir, dump_json
from prism_ai_lint.json_object_file import JsonObjectFile


class LocalMarketplace:
    """Where a generated plugin lives, and the edits that make Claude Code know it."""

    MAX_NAME = 64
    KEBAB = re.compile(rf"[a-z0-9][a-z0-9-]{{0,{MAX_NAME - 1}}}")

    def __init__(self, policy: dict) -> None:
        self.folder = config_dir() / "local-marketplace"
        # The policy may come from a scanned project: only a plain kebab-case name may reach the user's settings.
        name = str(policy["restructure"]["marketplace_name"])
        self.name = name if self.KEBAB.fullmatch(name) else "personal"
        self.name = self._catalogue().data["name"]  # a catalogue that is there keeps its name

    def plugin_folder(self, plugin: str) -> Path:
        # The name becomes a directory under the marketplace: never let it leave it.
        if not self.KEBAB.fullmatch(plugin):
            raise ValueError(f"invalid plugin name {plugin!r}: kebab-case, at most {self.MAX_NAME} characters")
        return self.folder / "plugins" / plugin

    def free_plugin(self, name: str) -> str:
        """name, or name-2, name-3... when it is taken. The items of a scanned repository never join a plugin
        that is there already: where the user has enabled it, they would load in every project."""
        taken = {entry.get("name") for entry in self._catalogue().data["plugins"]}
        enabled = self._user_settings().data.get("enabledPlugins")
        if isinstance(enabled, dict):
            taken |= {key.partition("@")[0] for key in enabled}  # of any marketplace: this folder may have had its name
        for number in itertools.count(1):
            suffix = "" if number == 1 else f"-{number}"
            plugin = name[: self.MAX_NAME - len(suffix)] + suffix
            if plugin not in taken and not os.path.lexists(self.plugin_folder(plugin)):
                break
        return plugin

    def registration(self, plugin: str, description: str) -> dict[Path, tuple[str, str]]:
        """The (old, new) texts that register a new plugin.
        Nothing is written: a refusal here comes before the caller moves an item."""
        catalogue, settings = self._catalogue(), self._user_settings()
        entry = {"name": plugin, "source": f"./plugins/{plugin}", "description": description}
        catalogue.data["plugins"].append(entry)
        manifest = self.plugin_folder(plugin) / ".claude-plugin" / "plugin.json"
        edits = {manifest: ("", dump_json({"name": plugin, "version": "1.0.0", "description": description}))}
        return edits | catalogue.edit() | self._known_to_the_user(settings)

    def _catalogue(self) -> JsonObjectFile:
        catalogue = JsonObjectFile(self.folder / ".claude-plugin" / "marketplace.json")
        name = catalogue.data.setdefault("name", self.name)
        if not (isinstance(name, str) and self.KEBAB.fullmatch(name)):
            raise OSError(f"{catalogue.path}: the name {name!r} is not in kebab-case; repair it first")
        catalogue.data.setdefault("owner", {"name": "local"})
        plugins = catalogue.data.setdefault("plugins", [])
        if not isinstance(plugins, list) or not all(isinstance(entry, dict) for entry in plugins):
            raise OSError(f"{catalogue.path}: 'plugins' is not a list of objects; repair it first")
        return catalogue

    @staticmethod
    def _user_settings() -> JsonObjectFile:
        return JsonObjectFile(config_dir() / "settings.json")

    def _known_to_the_user(self, settings: JsonObjectFile) -> dict[Path, tuple[str, str]]:
        """The edit that adds the marketplace to the settings of the user, or none when it is there."""
        known = settings.data.setdefault("extraKnownMarketplaces", {})
        if not isinstance(known, dict):
            raise OSError(f"{settings.path}: 'extraKnownMarketplaces' is not an object; repair it first")
        if self.name not in known:
            known[self.name] = {"source": {"source": "directory", "path": str(self.folder)}}
            return settings.edit()
        source = known[self.name].get("source") if isinstance(known[self.name], dict) else None
        path = source.get("path") if isinstance(source, dict) else None
        if not isinstance(path, str) or Path(path).expanduser().resolve() != self.folder.resolve():
            raise OSError(
                f"{settings.path}: the marketplace {self.name!r} leads elsewhere than {self.folder}; "
                "choose another [restructure] marketplace_name in your own policy file (--policy)"
            )
        return {}
