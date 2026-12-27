"""What one repository walk finds for the design checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DesignScan:
    """Contracts, symlinks out of the project, symlink aliases, and the files the content checks compare with."""

    designs: list[Path] = field(default_factory=list)
    external: list[Path] = field(default_factory=list)
    aliases: dict[Path, list[Path]] = field(default_factory=dict)
    packages: list[Path] = field(default_factory=list)  # package.json files
    styles: list[Path] = field(default_factory=list)  # stylesheets, where theme tokens are declared
