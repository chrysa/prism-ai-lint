"""The license declared by the package metadata, the NOTICE and the LICENSE text agree.
A shared-standards sync once replaced the Apache-2.0 text with MIT while pyproject.toml,
NOTICE, the README badge and the Docker label kept Apache-2.0."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_license_text_matches_the_declared_spdx_expression():
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["license"]
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert declared == "Apache-2.0"
    assert "Apache License" in text and "Version 2.0, January 2004" in text
    assert "Apache License, Version 2.0" in (ROOT / "NOTICE").read_text(encoding="utf-8")
