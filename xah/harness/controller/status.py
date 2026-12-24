from enum import StrEnum, auto


class Status(StrEnum):
    READY = auto()
    RUNNING = auto()
    CANCELLED = auto()
    COMPLETED = auto()
    FAILED = auto()
    CLOSED = auto()
    DISCONNECTED = auto()


class Event(StrEnum):
    AGENT_MESSAGE_CHUNK = auto()
