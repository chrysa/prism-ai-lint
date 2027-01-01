"""Skills, agents and commands that are loaded together and repeat each other."""

from __future__ import annotations

import hashlib
import itertools
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

from prism_ai_lint._markup import split_frontmatter
from prism_ai_lint._runtime import read_text
from prism_ai_lint.item_clusters import ItemClusters
from prism_ai_lint.report import Report


class DuplicateFinder:
    """Finds and reports duplicates. Read only: nothing is moved here, the -i review does that."""

    STOPWORDS = frozenset(
        """a an and are as at be by for from in into is it its of on or that the this to use used using
when with without you your via across any all can will should must who what which also more most very
agent agents skill skills specialist specialists expert experts helps help assistant claude code tasks task
based work works working user users project projects""".split()
    )
    MIN_WORD = 3  # letters
    MIN_WORDS = 4  # shorter descriptions say too little to be compared
    MIN_BODY = 200  # characters: below, two bodies can be equal by chance
    SIMILAR = 0.6  # share of common words
    MIN_FAMILY = 3  # items, and letters of the common name prefix
    FAMILY_BODY = 0.85  # likeness of two bodies of one template
    FAMILY_SHARE = 0.8  # share of the members that must follow the template
    MAX_NAMES = 4  # listed in a message
    MANY_PROJECTS = 5
    PATTERNS = (("skill", "skills/*/SKILL.md"), ("agent", "agents/**/*.md"), ("command", "commands/**/*.md"))

    @classmethod
    def words(cls, text: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= cls.MIN_WORD and w not in cls.STOPWORDS}

    @classmethod
    def body_hash(cls, text: str) -> str:
        """Hash of the text after the frontmatter, white space aside; empty for a short body."""
        body = text.lstrip("\ufeff \t\r\n")
        if body.startswith("---") and (end := body.find("\n---", 3)) != -1:
            body = body[end + 4 :]
        body = re.sub(r"\s+", " ", body).strip()
        return hashlib.sha256(body.encode()).hexdigest() if len(body) > cls.MIN_BODY else ""

    @classmethod
    def _item(cls, kind: str, file: Path, root: Path) -> dict[str, Any]:
        text = read_text(file) or ""
        meta = split_frontmatter(text)[0] or {}
        name = file.parent.name if kind == "skill" else file.stem
        if kind == "agent":
            name = meta.get("name") or name
        desc = meta.get("description", "")
        return {
            "kind": kind,
            "root": root,  # the folder of items that holds it: the one of the user, or of a repository
            "name": name,
            "path": file.parent if kind == "skill" else file,
            "file": file,
            "desc": desc,
            "hash": cls.body_hash(text),
            "lines": text.count("\n") + 1,
            "words": cls.words(name.replace("-", " ") + " " + desc),
        }

    @classmethod
    def collect(cls, roots: list[Path]) -> list[dict]:
        return [
            cls._item(kind, file, root)
            for root in roots
            for kind, pattern in cls.PATTERNS
            for file in sorted(root.glob(pattern))
            if not (kind == "skill" and "synced" in file.parts)
        ]

    @classmethod
    def find(cls, items: list[dict], focus: set[int] | None = None) -> list[tuple[str, list[dict]]]:
        """Clusters of duplicates. With a focus (positions), only pairs that touch it count."""
        clusters = ItemClusters(len(items), focus)
        by_hash: dict[str, list[int]] = {}
        by_name: dict[tuple[str, str], list[int]] = {}
        by_kind: dict[str, list[int]] = {}
        for i, it in enumerate(items):
            if it["hash"]:
                by_hash.setdefault(it["hash"], []).append(i)
            kind = "skill" if it["kind"] == "command" else it["kind"]  # both answer to /name
            by_name.setdefault((kind, it["name"].lower()), []).append(i)
            if len(it["words"]) >= cls.MIN_WORDS:
                by_kind.setdefault(it["kind"], []).append(i)
        for why, groups in (("DUP_EXACT", by_hash.values()), ("DUP_NAME", by_name.values())):
            for group in groups:
                for i, j in itertools.combinations(group, 2):
                    clusters.join(i, j, why)
        for bucket in by_kind.values():
            cls._join_similar(items, bucket, clusters)
        return [(why, [items[i] for i in members]) for why, members in clusters.groups()]

    @classmethod
    def _join_similar(cls, items: list[dict], bucket: list[int], clusters: ItemClusters) -> None:
        for i, j in itertools.combinations(bucket, 2):
            a, b = items[i]["words"], items[j]["words"]
            # The sizes alone rule out most pairs, before the costly intersection.
            if min(len(a), len(b)) < cls.SIMILAR * max(len(a), len(b)) or not clusters.in_focus(i, j):
                continue
            common = len(a & b)
            if common and common / (len(a) + len(b) - common) >= cls.SIMILAR:
                clusters.join(i, j, "DUP_SIMILAR")

    @classmethod
    def in_sessions(cls, user_roots: list[Path], project_roots: list[Path]) -> list[tuple[str, list[dict]]]:
        """Duplicates that coexist in one session: user scope alone, then user scope + each project."""
        user_items = cls.collect([r for r in user_roots if r.is_dir()])
        found = cls.find(user_items)
        for root in project_roots:
            if project := cls.collect([root] if root.is_dir() else []):
                found += cls.find(project + user_items, focus=set(range(len(project))))
        once: dict[frozenset[str], tuple[str, list[dict]]] = {}
        for why, members in found:
            once.setdefault(frozenset(str(m["path"]) for m in members), (why, members))
        return list(once.values())

    @staticmethod
    def suggest_keeper(members: list[dict]) -> dict:
        """The member worth keeping among near-duplicates: the richest description, then the shortest path."""
        return min(members, key=lambda m: (-len(m["desc"]), len(str(m["path"])), str(m["path"])))

    @classmethod
    def _follows(cls, body: str, template: str) -> bool:
        a, b = set(body.split()), set(template.split())
        return body == template or len(a & b) / max(1, len(a | b)) >= cls.FAMILY_BODY

    @classmethod
    def is_generated_family(cls, members: list[dict]) -> bool:
        """Items built from one template (only names or model ids differ): a family, not duplicates."""
        stem = os.path.commonprefix([m["name"] for m in members])
        if len(members) < cls.MIN_FAMILY or len(stem) < cls.MIN_FAMILY:
            return False
        bodies = []
        for m in members:
            text = read_text(m["file"]) or ""
            own = m["name"][len(stem) :]
            for form in sorted({own, *(own.replace("-", c) for c in ". _")}, key=len, reverse=True):
                if form:
                    text = text.replace(form, "V")
            text = re.sub(r"\b[\w.-]*V[\w.-]*\b", "V", text)
            bodies.append(re.sub(r"\s+", " ", text))
        template = max(set(bodies), key=bodies.count)
        return sum(cls._follows(body, template) for body in bodies) >= cls.FAMILY_SHARE * len(members)

    @classmethod
    def split(cls, groups: list[tuple[str, list[dict]]]) -> tuple[list[list[dict]], list[tuple[str, list[dict]]]]:
        """The generated families of groups, and the groups that hold none. A family has the items of one root: what
        a repository ships must not take the items of the user along."""
        families: dict[frozenset[str], list[dict]] = {}
        others = []
        for why, members in groups:
            by_root: dict[Path, list[dict]] = {}
            if why == "DUP_SIMILAR" and cls.is_generated_family(members):
                for member in members:
                    by_root.setdefault(member["root"], []).append(member)
            if found := [part for part in by_root.values() if cls.is_generated_family(part)]:
                families |= {frozenset(str(member["path"]) for member in part): part for part in found}
            else:
                others.append((why, members))
        return list(families.values()), others

    @classmethod
    def check(cls, user_roots: list[Path], project_roots: list[Path], rep: Report) -> None:
        groups = cls.in_sessions(user_roots, project_roots)
        rep.stats["duplicate groups"] = len(groups)
        families, others = cls.split(groups)
        for members in families:
            cls._report_family(members, rep)
        for why, members in others:
            cls._report_group(why, members, rep)
        cls._report_copies(project_roots, rep)

    @staticmethod
    def _report_family(members: list[dict], rep: Report) -> None:
        stem = os.path.commonprefix([m["name"] for m in members]).rstrip("-_")
        tokens = sum((len(m["desc"]) + 40) // 4 for m in members)
        rep.add(
            "info",
            "DUP_FAMILY",
            members[0]["path"],
            f"{stem}-*: {len(members)} {members[0]['kind']}s from one template (~{tokens} tokens/session); "
            "not duplicates, a plugin keeps them out of unrelated sessions (-i)",
        )

    @classmethod
    def _report_group(cls, why: str, members: list[dict], rep: Report) -> None:
        names = ", ".join(f"{m['kind']}:{m['name']}" for m in members[: cls.MAX_NAMES])
        more = " ..." if len(members) > cls.MAX_NAMES else ""
        keeper = cls.suggest_keeper(members)
        rep.add(
            "info" if why == "DUP_SIMILAR" else "warn",
            why,
            members[0]["path"],
            f"{len(members)} items loaded together: {names}{more}; suggested keeper: "
            f"{keeper['kind']}:{keeper['name']}; nothing is moved until you run -i",
        )

    @classmethod
    def _report_copies(cls, project_roots: list[Path], rep: Report) -> None:
        copies = Counter(sk.parent.name for root in project_roots for sk in root.glob("skills/*/SKILL.md"))
        for name, count in copies.most_common():
            if count >= cls.MANY_PROJECTS:
                rep.add(
                    "info",
                    "DUP_ACROSS_PROJECTS",
                    f"skill {name}",
                    f"copied in {count} projects: a shared plugin or the user scope would keep one copy",
                )
