"""The release image contract: pinned base, non-root user, no pip left behind, CLI entrypoint."""

from __future__ import annotations

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).resolve().parent.parent / "Dockerfile").read_text(encoding="utf-8")


def test_base_images_are_pinned_by_digest_or_exact_tag():
    froms = re.findall(r"^FROM\s+(\S+)", DOCKERFILE, flags=re.MULTILINE)
    assert froms and all("@sha256:" in ref for ref in froms)
    assert ":latest" not in DOCKERFILE


def test_runs_as_a_non_root_user():
    users = re.findall(r"^USER\s+(\S+)", DOCKERFILE, flags=re.MULTILINE)
    assert users and users[-1] not in ("root", "0")


def test_pip_is_removed_from_the_runtime_image():
    assert "pip uninstall --yes" in DOCKERFILE


def test_entrypoint_is_the_cli():
    assert 'ENTRYPOINT ["prism-ai-lint"]' in DOCKERFILE
