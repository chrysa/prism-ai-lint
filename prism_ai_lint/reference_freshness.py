"""Age of the embedded reference data: which documentation pages it mirrors and when they were last read."""

from __future__ import annotations

import datetime as dt
import os

from prism_ai_lint._reference import REFERENCE_SOURCES
from prism_ai_lint.report import Report


class ReferenceFreshness:
    """Reports reference groups that were last compared with their page too long ago. Offline: it reads the dates
    stored beside the data, never the pages."""

    @staticmethod
    def today() -> dt.date:
        """The current UTC date, or the date of SOURCE_DATE_EPOCH (reproducible runs and tests)."""
        epoch = os.environ.get("SOURCE_DATE_EPOCH", "")
        if epoch.isascii() and epoch.isdigit():
            try:
                return dt.datetime.fromtimestamp(int(epoch), dt.UTC).date()
            except (OverflowError, OSError, ValueError):
                pass
        return dt.datetime.now(dt.UTC).date()

    @staticmethod
    def observed() -> dict[str, dt.date]:
        """Group name -> date of the last comparison, oldest first."""
        dates = {name: dt.date.fromisoformat(row[1]) for name, row in REFERENCE_SOURCES.items()}
        return dict(sorted(dates.items(), key=lambda item: (item[1], item[0])))

    @classmethod
    def oldest(cls) -> str:
        """ISO date of the group checked the longest ago."""
        return next(iter(cls.observed().values())).isoformat()

    @classmethod
    def stale(cls, max_age_days: int, today: dt.date) -> dict[str, dt.date]:
        """Groups older than max_age_days on that day."""
        return {name: seen for name, seen in cls.observed().items() if (today - seen).days > max_age_days}

    @classmethod
    def check(cls, policy: dict, rep: Report, today: dt.date | None = None) -> None:
        """One info finding naming the stale groups. A max_age_days that is not a positive number turns it off."""
        limit = policy["freshness"]["max_age_days"]
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            return
        stale = cls.stale(limit, today or cls.today())
        if stale:
            groups = ", ".join(f"{name} ({seen.isoformat()})" for name, seen in stale.items())
            rep.add(
                "info",
                "REFERENCE_STALE",
                "prism-ai-lint",
                f"reference data last compared with the docs more than {limit} days ago: {groups}",
            )

    @classmethod
    def table(cls, today: dt.date | None = None) -> str:
        """One line per group, oldest first: age in days, date, name, source."""
        day = today or cls.today()
        return "\n".join(
            f"{(day - seen).days:>5} d  {seen.isoformat()}  {name:<17} {REFERENCE_SOURCES[name][0]}"
            for name, seen in cls.observed().items()
        )
