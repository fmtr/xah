from enum import StrEnum, auto


class Status(StrEnum):
    """

    Lifecycle state of a controller-managed agent session.

    """

    READY = auto()
    RUNNING = auto()
    CANCELLED = auto()
    COMPLETED = auto()
    FAILED = auto()
    CLOSED = auto()
    DISCONNECTED = auto()


class Event(StrEnum):
    """

    Session update a controller reports while a turn runs.

    """

    AGENT_MESSAGE_CHUNK = auto()
