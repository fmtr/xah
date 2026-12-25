from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic_acp.models import ModelOverride


@dataclass
class UsageReporter:
    """

    Collect context usage reported by the context manager for one run.

    """

    active_model: ModelOverride | None = None
    used: int | None = None
    size: int | None = None

    def report(self, _fraction: float, used: int, size: int) -> None:
        """

        Record the latest usage figures for the active session.

        """
        self.used = used
        self.size = size

    def begin(self, active_model: ModelOverride | None) -> None:
        """

        Reset the reported figures for a new prompt run.

        """
        self.active_model = active_model
        self.used = None
        self.size = None


@dataclass
class UsageReporterRegistry:
    """

    Keep independent context usage state for each ACP session.

    """

    reporters: dict[str, UsageReporter] = field(default_factory=dict)

    def for_session(self, session_id: str) -> UsageReporter:
        """

        Return the reporter for a session, creating it on first use.

        """
        reporter = self.reporters.get(session_id)
        if reporter is None:
            reporter = UsageReporter()
            self.reporters[session_id] = reporter
        return reporter
