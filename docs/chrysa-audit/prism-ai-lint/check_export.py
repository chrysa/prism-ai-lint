"""Deterministic reception check of this mission export (read-only).

Run from the repository root: `python3 docs/chrysa-audit/prism-ai-lint/check_export.py`.
Checks artefact hashes, JSONL validity, required relation fields, consumer -> provider orientation,
self-loops, duplicate ids, cycles (strongly connected components) and that every git evidence commit exists.
Exit 0 when every check passes, 1 otherwise."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RELATION_FIELDS = ("stable_id", "consumer_id", "provider_id", "kind", "state", "evidence_ref", "observed_at")
STATES = {"declared", "observed", "proposed", "disputed", "retired"}
COMMIT_RE = re.compile(r"git:prism-ai-lint@([0-9a-f]{7,40})")


def load_jsonl(name: str) -> list[dict]:
    return [json.loads(line) for line in (HERE / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def _reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    seen: set[str] = set()
    todo = list(graph.get(start, ()))
    while todo:
        node = todo.pop()
        if node not in seen:
            seen.add(node)
            todo.extend(graph.get(node, ()))
    return seen


def strongly_connected(edges: list[tuple[str, str]]) -> list[list[str]]:
    """Components of more than one node, or a node reaching itself: the dependency cycles."""
    graph: dict[str, set[str]] = {}
    for consumer, provider in edges:
        graph.setdefault(consumer, set()).add(provider)
    reach = {node: _reachable(graph, node) for node in graph}
    cyclic = sorted(node for node, seen in reach.items() if node in seen)
    components = {tuple(sorted(n for n in cyclic if n in reach[node] and node in reach[n])) for node in cyclic}
    return [list(c) for c in sorted(components)]


def commit_exists(sha: str) -> bool:
    probe = subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True, check=False)
    return probe.returncode == 0


def main() -> int:
    errors: list[str] = []
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    for art in manifest["artefacts"]:
        digest = hashlib.sha256((HERE / art["path"]).read_bytes()).hexdigest()
        if digest != art["sha256"]:
            errors.append(f"hash mismatch: {art['path']}")
    listed = {a["path"] for a in manifest["artefacts"]} | {"manifest.json"}
    errors += [f"unlisted file: {p.name}" for p in HERE.iterdir() if p.is_file() and p.name not in listed]

    findings = load_jsonl("findings.jsonl")
    relations = load_jsonl("relations.jsonl")
    for kind, rows, key in (("finding", findings, "finding_id"), ("relation", relations, "stable_id")):
        ids = [r[key] for r in rows]
        errors += [f"duplicate {kind} id: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for rel in relations:
        errors += [f"{rel.get('stable_id')}: missing {f}" for f in RELATION_FIELDS if not rel.get(f)]
        if rel["consumer_id"] == rel["provider_id"]:
            errors.append(f"{rel['stable_id']}: self-loop")
        if rel["state"] not in STATES:
            errors.append(f"{rel['stable_id']}: unknown state {rel['state']}")
    cycles = strongly_connected([(r["consumer_id"], r["provider_id"]) for r in relations if r["state"] != "retired"])
    errors += [f"cycle: {' -> '.join(c)}" for c in cycles]
    evidence = [r["evidence_ref"] for r in findings + relations]
    errors += [
        f"evidence commit not found: {sha}" for e in evidence for sha in COMMIT_RE.findall(e) if not commit_exists(sha)
    ]

    print(
        f"artefacts {len(manifest['artefacts'])}, findings {len(findings)}, relations {len(relations)}, cycles {len(cycles)}"
    )
    for error in errors:
        print(f"FAIL {error}")
    print("PASS" if not errors else f"FAIL ({len(errors)})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
