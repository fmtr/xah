from enum import StrEnum, auto


class Status(StrEnum):
    STARTING = auto()
    READY = auto()
    QUEUED = auto()
    RUNNING = auto()
    PERMISSION = auto()
    CANCELLING = auto()
    CANCELLED = auto()
    COMPLETED = auto()
    FAILED = auto()
    INTERRUPTED = auto()
    DISCARDED = auto()
    CLOSING = auto()
    CLOSED = auto()
    DISCONNECTED = auto()


class Event(StrEnum):
    AGENT_MESSAGE_CHUNK = auto()
    TOOL_CALL = auto()
    PROMPT = auto()
    CANCEL = auto()
    SHUTDOWN_ERROR = auto()


class View(StrEnum):
    SUMMARY = auto()
    HISTORY = auto()
    TOOLS = auto()
    EVENTS = auto()
    CONFIG = auto()
