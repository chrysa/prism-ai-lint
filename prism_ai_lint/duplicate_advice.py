"""What the interactive review (-i) recommends for a group of duplicates."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Iterator
from functools import cached_property
from pathlib import Path

from prism_ai_lint._runtime import config_dir


class DuplicateAdvice:
    """Which copies can go. What stays must keep working, so a copy that something else needs is not proposed."""

    HOLDERS = ("", ".claude", ".agents", ".codex")  # where a scanned root has its folders of items
    FOLDERS = ("skills", "agents", "commands")
    MAX_LINKS = 40  # on one path, as the system does: more is a loop

    def __init__(self, roots: Iterable[Path] = ()) -> None:
        self.roots = list(roots)

    def advise(self, why: str, members: list[dict]) -> tuple[list[int], str]:
        """The positions to remove, and the reason."""
        remove, reason = self._extra_copies(why, members)
        kept = [member for i, member in enumerate(members) if i not in remove]
        if why == "DUP_EXACT" and remove:
            remove = [i for i in remove if not self._holds_more(members[i], kept)]
            if not remove:
                return [], "même texte, mais fichiers joints différents : à toi de juger"
        safe = self.removable(members, remove)
        return safe, reason if safe or not remove else "un lien qui reste passe par l'autre copie : rien à retirer"

    @staticmethod
    def scope_of(member: dict) -> str:
        return "utilisateur" if member["path"].is_relative_to(config_dir()) else "projet"

    def _extra_copies(self, why: str, members: list[dict]) -> tuple[list[int], str]:
        kind = members[0]["kind"]
        if any(m["kind"] != kind for m in members):  # of one name, the skill runs and the command never does
            return [], "types différents (skill, commande, agent) : l'un ne remplace pas l'autre, rien n'est proposé"
        if why == "DUP_SIMILAR":
            return [], "proches mais pas identiques : à toi de juger (rien n'est proposé par défaut)"
        project = [i for i, m in enumerate(members) if self.scope_of(m) == "projet"]
        if 0 < len(project) < len(members):
            return self._extra_in_project(why, kind, project)
        mtimes = [m["file"].stat().st_mtime for m in members]
        best = max(
            range(len(members)), key=lambda i: (members[i]["lines"], mtimes[i], not members[i]["path"].is_symlink())
        )
        return [i for i in range(len(members)) if i != best], (
            "contenu identique : une seule copie suffit"
            if why == "DUP_EXACT"
            else "même nom au même niveau : Claude n'en voit qu'un, garder le plus complet"
        )

    @staticmethod
    def _extra_in_project(why: str, kind: str, project: list[int]) -> tuple[list[int], str]:
        """A user-scope item is never extra because of one project: it also serves every other project."""
        if why == "DUP_EXACT":
            return project, "copie du projet identique à ta version utilisateur : elle n'apporte rien"
        if kind in ("skill", "command"):
            return project, (
                "dans ce projet, la version utilisateur passe avant : la copie du projet n'est jamais utilisée"
            )
        return [], (
            "pour les agents, la version du projet remplace la tienne dans ce projet : "
            "surcharge probablement voulue, rien n'est proposé"
        )

    def _holds_more(self, member: dict, kept: list[dict]) -> bool:
        """True when no kept copy has all the files that come with this one."""
        own = self._companions(member).items()
        return not any(own <= self._companions(other).items() for other in kept)

    @staticmethod
    def _companions(member: dict) -> dict[str, str]:
        """The files of a skill next to its SKILL.md: name -> digest of the content."""
        found: dict[str, str] = {}
        if member["kind"] != "skill":
            return found
        for base, folders, files in os.walk(member["path"]):
            for path in (Path(base, name) for name in (*folders, *files)):
                name = str(path.relative_to(member["path"]))
                if path.is_dir() and path.is_symlink():
                    found[name] = str(path.resolve())
                elif path.is_file() and name != "SKILL.md":
                    try:
                        with path.open("rb") as file:
                            found[name] = hashlib.file_digest(file, "sha256").hexdigest()
                    except OSError:
                        found[name] = str(path)  # unreadable: like no other file
        return found

    def removable(self, members: list[dict], remove: list[int]) -> list[int]:
        """The positions of remove, without the copies that something which stays needs: a kept member, or a link
        below the folders of items. What such a copy needs in turn stays as well."""
        going = {i: members[i]["path"].parent.resolve() / members[i]["path"].name for i in remove}
        while going:
            stay = [m["file"] for i, m in enumerate(members) if i not in going]
            stay += [link for link in self.links if not self._inside(link.parent.resolve() / link.name, going)]
            needed = {i for path in stay for step in self._steps(path) for i in self._inside(step, going)}
            if not needed:
                break
            going = {i: place for i, place in going.items() if i not in needed}
        return list(going)

    @staticmethod
    def _inside(path: Path, going: dict[int, Path]) -> list[int]:
        return [i for i, place in going.items() if path.is_relative_to(place)]

    @cached_property
    def links(self) -> list[Path]:
        """Every link below the folders of items, and those folders when they are links."""
        found = []
        for top in (root / holder / name for root in self.roots for holder in self.HOLDERS for name in self.FOLDERS):
            found += [top] if top.is_symlink() else []
            for base, folders, files in os.walk(top):  # nothing when top does not exist
                found += [path for name in (*folders, *files) if (path := Path(base, name)).is_symlink()]
        return found

    @classmethod
    def _steps(cls, path: Path) -> Iterator[Path]:
        """Each link that opening path goes through, where it really is, then the place where path ends."""
        here, left = Path(path.absolute().anchor), [*reversed(path.absolute().parts[1:])]
        followed = 0
        while left:
            part = left.pop()
            here = here.parent if part == ".." else here / part
            if followed < cls.MAX_LINKS and here.is_symlink():
                yield here
                followed += 1
                target = here.readlink()
                here = Path(target.anchor) if target.is_absolute() else here.parent
                left += reversed(target.parts[1:] if target.is_absolute() else target.parts)
        yield here
