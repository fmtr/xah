from typing import Self

from corio.enums import MapEnum


class TodoStatus(MapEnum):
    """

    Todo lifecycle states, each with a description and display icon.

    """

    PENDING = "pending", "The todo has not been started.", "⏳"
    IN_PROGRESS = "in_progress", "The todo is currently being worked on.", "🔄"
    COMPLETED = "completed", "The todo is finished.", "✅"
    BLOCKED = "blocked", "The todo is blocked.", "⛔"

    def __new__(cls, value: str, description: str, icon: str) -> Self:
        """

        Attach each member's description and display icon.

        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.description = description
        member.icon = icon
        return member
