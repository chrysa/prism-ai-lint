#!/usr/bin/env python3
"""List the embedded reference groups by age, oldest first, to plan a documentation refresh."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from prism_ai_lint.reference_freshness import ReferenceFreshness  # the clone is not installed

if __name__ == "__main__":
    sys.stdout.write(ReferenceFreshness.table() + "\n")
