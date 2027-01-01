"""What the interactive review (-i) recommends for a group of duplicates."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from collections.abc import Iterable
from functools import cached_property
from pathlib import Path

from prism_ai_lint._markup import frontmatter_block
from prism_ai_lint._runtime import config_dir, read_text
from prism_ai_lint.link_steps import LinkSteps


class DuplicateAdvice:
    """Which copies can go: only the copy of a text that stays, and never one that something else needs."""

    HOLDERS = ("", ".claude", ".agents", ".codex")  # where a scanned root has its folders of items
    FOLDERS = ("skills", "agents", "commands")
    KINDS = ("skill", "agent", "command")

    def __init__(self, roots: Iterable[Path] = ()) -> None:
        self.roots = list(roots)

    def advise(self, why: str, members: list[dict]) -> tuple[list[int], str]:
        """The positions to remove, and the reason. A group has the label of its strongest link (why), so it can
        also hold an item that is only similar: each item is compared with the ones that stay."""
        copies: dict[str, list[int]] = {}
        for i, member in enumerate(members):
            copies.setdefault(self._text(member), []).append(i)
        extra: dict[int, str] = {}
        for same in copies.values():
            extra |= self._extra_copies(members, same)
        scopes = [self.scope_of(member) for member in members]
        if "projet" in scopes:  # two items of the user can meet only through what a repository ships
            extra = {i: reason for i, reason in extra.items() if scopes[i] == "projet"}
        if safe := self.removable(members, sorted(extra)):
            return safe, " ; ".join(dict.fromkeys(extra[i] for i in safe))
        if extra:
            return [], "un lien qui reste passe par l'autre copie : rien à retirer"
        return [], self._why_nothing(why, members, alike=len(copies) < len(members))

    @staticmethod
    def scope_of(member: dict) -> str:
        """A repository can lie below the folder of the user: where the item was found counts, not its path."""
        return "utilisateur" if member["root"].resolve() == config_dir().resolve() else "projet"

    @staticmethod
    def _text(member: dict) -> str:
        """What makes two items copies of each other: the header without the name, and the body."""
        text = read_text(member["file"])
        if text is None:
            return str(member["file"])  # unreadable: like no other text
        header = frontmatter_block(text)
        unnamed = "\n".join(line for line in header.splitlines() if not line.startswith("name:"))
        return "\n".join(line.rstrip() for line in text.replace(header, unnamed, 1).strip().splitlines())

    def _extra_copies(self, members: list[dict], same: list[int]) -> dict[int, str]:
        """Among copies of one text: the positions that can go, and why."""
        shadowed = self._shadowed(members, same)
        extra = dict.fromkeys(shadowed, "le skill de même nom passe avant : la commande ne s'exécute jamais")
        for kind in self.KINDS:
            alike = [i for i in same if members[i]["kind"] == kind and i not in shadowed]
            project = [i for i in alike if self.scope_of(members[i]) == "projet"]
            if 0 < len(project) < len(alike):  # a user-scope item also serves every other project: it stays
                going, reason = project, "copie du projet identique à ta version utilisateur : elle n'apporte rien"
            else:
                best = max(alike, key=lambda i: self._freshness(members[i]), default=None)
                going, reason = [i for i in alike if i != best], "contenu identique : une seule copie suffit"
            kept = [members[i] for i in alike if i not in going]
            extra |= {i: reason for i in going if not self._holds_more(members[i], kept)}
        return extra

    def _shadowed(self, members: list[dict], positions: Iterable[int]) -> list[int]:
        """The commands that never run, because a skill of the same scope has their name (COMMAND_SHADOWED)."""
        chosen = [(i, members[i], self.scope_of(members[i])) for i in positions]
        skills = {(scope, member["name"]) for _, member, scope in chosen if member["kind"] == "skill"}
        return [
            i
            for i, member, scope in chosen
            if member["kind"] == "command"
            and member["path"].parent.name == "commands"  # below a folder, that folder is in its name
            and (scope, member["name"]) in skills
        ]

    @staticmethod
    def _freshness(member: dict) -> tuple[float, bool]:
        return member["file"].stat().st_mtime, not member["path"].is_symlink()

    def _why_nothing(self, why: str, members: list[dict], *, alike: bool) -> str:
        kinds = {member["kind"] for member in members}
        two_scopes = len({self.scope_of(member) for member in members}) > 1
        reasons = (
            (
                bool(self._shadowed(members, range(len(members)))),
                "le skill passe avant la commande de même nom, mais leurs textes diffèrent : à toi de juger",
            ),
            (
                len(kinds) > 1,
                "types différents (skill, commande, agent) : l'un ne remplace pas l'autre, rien n'est proposé",
            ),
            (
                alike and two_scopes,
                "même texte, mais rien à retirer du projet : tes propres doublons ont leur groupe à part",
            ),
            (alike, "même texte, mais fichiers joints différents : à toi de juger"),
            (why == "DUP_SIMILAR", "proches mais pas identiques : à toi de juger (rien n'est proposé par défaut)"),
            (
                two_scopes and kinds == {"agent"},
                "pour les agents, la version du projet remplace la tienne dans ce projet : "
                "surcharge probablement voulue, rien n'est proposé",
            ),
            (why == "DUP_EXACT", "même corps, mais en-têtes différents : à toi de juger"),
            (two_scopes, "ta version passe avant celle du projet, mais leurs textes diffèrent : à toi de juger"),
        )
        return next(
            (reason for applies, reason in reasons if applies),
            "même nom au même niveau, mais textes différents : Claude n'en voit qu'un, à toi de juger",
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
            links = {link for place in going.values() for link in self._links_into.get(place, ())}
            stay += [link for link in links if not self._inside(link.parent.resolve() / link.name, going)]
            needed = {i for path in stay for step in LinkSteps.of(path) for i in self._inside(step, going)}
            if not needed:
                break
            going = {i: place for i, place in going.items() if i not in needed}
        return list(going)

    @staticmethod
    def _inside(path: Path, going: dict[int, Path]) -> list[int]:
        return [i for i, place in going.items() if path.is_relative_to(place)]

    @cached_property
    def _links_into(self) -> dict[Path, set[Path]]:
        """For each place: the links that went through it, or through something inside it, when the review began."""
        found: dict[Path, set[Path]] = defaultdict(set)
        for link in self.links:
            for step in LinkSteps.of(link):
                for place in (step, *step.parents):
                    found[place].add(link)
        return found

    @cached_property
    def links(self) -> list[Path]:
        """Every link below the folders of items, and those folders when they are links."""
        found = []
        for top in (root / holder / name for root in self.roots for holder in self.HOLDERS for name in self.FOLDERS):
            found += [top] if top.is_symlink() else []
            for base, folders, files in os.walk(top):  # nothing when top does not exist
                found += [path for name in (*folders, *files) if (path := Path(base, name)).is_symlink()]
        return found
