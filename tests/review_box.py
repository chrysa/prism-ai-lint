"""The bench of the interactive review tests: one scanned repository, one user folder, the actions and their undo."""

from __future__ import annotations

import os
import subprocess

import pytest

from prism_ai_lint.duplicate_advice import DuplicateAdvice
from prism_ai_lint.duplicate_finder import DuplicateFinder
from prism_ai_lint.restore_log import RestoreLog

OUTSIDE = "outside the scanned folders"
CROSSING = "outside its own repository"
MARKETPLACE = "local-marketplace/.claude-plugin/marketplace.json"
LOCKS = pytest.mark.skipif(os.geteuid() == 0, reason="root writes into read-only files and folders")


def item(name, about="Item", body="Body"):
    return f"---\nname: {name}\ndescription: {about} {name}\n---\n{body} of {name}\n"


def family(stem, about="Reviews the weekly release notes of the platform team for"):
    return {f".claude/agents/{stem}-{i}.md": item(f"{stem}-{i}", about) for i in range(3)}


def skills(stem, count=3):
    return {f".claude/skills/{stem}-{i}/SKILL.md": item(f"{stem}-{i}") for i in range(count)}


def pack(folder, *names):
    return {f".claude/agents/{folder}/{name}.md": item(name) for name in names}


def steps(word):
    return "\n".join(f"{i}. {word} step {i}" for i in range(1, 20)) + "\n"


def procedure(title="Deploy", word="GUIDE"):
    return f"# P\n\n## {title}\n\n{steps(word)}"


def twins(older, newer):
    """Two skills of one text; the advice keeps the newer one."""
    return {
        f".claude/skills/{name}/SKILL.md": item("same") + "Long enough to be compared. " * 10 for name in (older, newer)
    }


PLUGINS = [
    pytest.param("agent-pack", pack("pack", "a0", "a1", "a2"), id="agent-pack"),
    pytest.param("skill-family", skills("kit"), id="skills"),
    pytest.param("generated", family("fam"), id="generated"),
]


class ReviewBox:
    """One scanned repository, the actions of a review session on it, and the undo script of that session."""

    def __init__(self, module, box, monkeypatch, files):
        self.module, self.monkeypatch, self.snapshot, self.run = module, monkeypatch, box.snapshot, box.run
        self.home, self.cfg, self.outside = box.home, box.cfg, box.outside
        self.repo = box.make_repo(files)
        self.claude = self.repo / ".claude"
        self.claude.mkdir(exist_ok=True)
        monkeypatch.setattr(module.state, "write_roots", (self.repo, box.cfg))
        self.policy = module.load_policy(None, [self.repo])
        self.trash = box.home / ".cache" / "prism-ai-lint" / "trash" / "session"
        self.restore = RestoreLog(self.trash / "restore.sh")

    def proposals(self, kind, user_scope=False):
        roots = [self.cfg, self.claude] if user_scope else [self.claude]
        return [p for p in self.module.compute_proposals(roots, [self.repo], self.policy) if p["kind"] == kind]

    def apply(self, proposal):
        return self.module.apply_proposal(proposal, self.policy, self.restore, self.trash)

    def age(self, name):
        """Make a skill of the repository older than the others."""
        os.utime(self.claude / "skills" / name / "SKILL.md", (0, 0))

    def _advice(self, user_scope):
        advice = DuplicateAdvice(self.module.state.write_roots)
        for why, members in DuplicateFinder.in_sessions([self.cfg] if user_scope else [], [self.claude]):
            remove, reason = advice.advise(why, members)
            yield sorted(str(members[i]["path"]) for i in remove), reason

    def advised(self, user_scope=True):
        """What the advice on duplicates removes, group by group."""
        return [remove for remove, _ in self._advice(user_scope)]

    def reasons(self):
        return [reason for _, reason in self._advice(user_scope=True)]

    def remove(self, path):
        """What the review does with a duplicate."""
        self.module._trash(path, self.trash, self.restore)

    def to_plugin(self, kind):
        if kind == "generated":
            members = DuplicateFinder.collect([self.claude, self.cfg])
            return self.module._family_to_plugin(members, "fam", self.policy, self.restore)
        (proposal,) = self.proposals(kind)
        return self.apply(proposal)

    def session(self, *replies, reply=None, user_scope=False):
        """A real -i session: its prompts get these replies in turn, or what reply(prompt) returns."""
        queue = iter(replies)
        self.monkeypatch.setattr("builtins.input", reply or (lambda prompt="": next(queue)))
        self.monkeypatch.setattr(self.module.sys.stdin, "isatty", lambda: True)
        app = self.module._tui_app()
        app.run(self.module.Report(), [self.repo], self.policy, user_scope)
        return app

    def undo(self, script=None, cwd=None):
        """Run the undo script; its exit code."""
        return subprocess.run(["sh", str(script or self.restore.script)], cwd=cwd, check=False, timeout=30).returncode

    def files(self):
        return self.snapshot(self.repo) | {f"user/{k}": v for k, v in self.snapshot(self.cfg).items()}

    def tree(self):
        """Everything a session can change: folders, links and modes included."""
        seen = {}
        for name, base in (("repo", self.repo), ("user", self.cfg), ("outside", self.outside)):
            for path in sorted(base.rglob("*")):
                if ".git" in path.relative_to(base).parts:
                    continue
                key = f"{name}/{path.relative_to(base)}"
                if path.is_symlink():
                    seen[key] = ("link", os.readlink(path))
                else:
                    seen[key] = (oct(path.stat().st_mode & 0o777), path.read_bytes() if path.is_file() else "folder")
        return seen

    def text(self):
        return b"\n".join(self.files().values()).decode()
