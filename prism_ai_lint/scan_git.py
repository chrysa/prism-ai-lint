"""Git calls in a scanned repository."""

from __future__ import annotations

from types import MappingProxyType

from prism_ai_lint.git_runner import GitRunner


class ScanGit(GitRunner):
    """Runs no program that the settings of the repository name, and opens no connection.

    Git starts the file monitor and the signature check of these settings for a mere question. A partial clone also
    fetches what it lacks, with a program of its choice, unless no protocol is allowed."""

    SETTINGS = ("-c", "core.fsmonitor=false", "-c", "log.showSignature=false")
    ENVIRONMENT = MappingProxyType({"GIT_ALLOW_PROTOCOL": ""})
