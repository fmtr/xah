from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import NotRequired, TypedDict, cast

from pydantic import JsonValue

from xah.server.acp import metadata
from xah.toolsets.terminal.terminal import TerminalStatus


class ActivityFilter(StrEnum):
    """

    Which activity rows a view should include.

    """

    ALL = auto()
    FAILURES = auto()


class CallUpdate(TypedDict):
    """

    One projected tool-call update fed to the activity log.

    """

    tool_call_id: str
    field_meta: NotRequired[dict[str, JsonValue]]
    title: NotRequired[str]
    kind: NotRequired[str]
    status: NotRequired[str]
    raw_input: NotRequired[JsonValue]
    raw_output: NotRequired[JsonValue]
    content: NotRequired[list[dict[str, JsonValue]]]


def preview(text: str, limit: int = 360) -> str:
    """

    Truncate text to the given length with an ellipsis.

    """
    if len(text) <= limit:
        return text
    return f'{text[:limit - 1]}…'


@dataclass(slots=True)
class Action:
    """

    One tool call summarized for subagent activity inspection.

    """

    call_id: str
    turn: int
    first_event: int
    last_event: int
    title: str = ''
    kind: str = ''
    status: str = ''
    command: str = ''
    tool_name: str | None = None
    terminal_id: str | None = None
    terminal_status: str | None = None
    failure_event: int | None = None
    exit_code: int | None = None
    result_preview: str = ''
    preview_event: int | None = None

    def update(self, data: CallUpdate, index: int) -> None:
        """

        Merge one tool-call update into this action's state.

        """
        self.last_event = index
        if 'kind' in data:
            self.kind = data['kind']
        if 'title' in data:
            self.title = preview(data['title'])
        if 'status' in data:
            self.status = data['status']
        inputs = data.get('raw_input')
        command = (inputs.get('command') or inputs.get('script')) if isinstance(inputs, dict) else inputs
        if isinstance(command, str):
            self.command = preview(command)
        result = self.output_preview(data)
        if result:
            self.result_preview = result
            self.preview_event = index
        fields = data.get('field_meta', {})
        name = fields.get(metadata.TOOL_NAME)
        if self.tool_name is None and isinstance(name, str):
            self.tool_name = name
        terminal_id = fields.get(metadata.TERMINAL_ID)
        if isinstance(terminal_id, str):
            self.terminal_id = terminal_id
        status = fields.get(metadata.TERMINAL_STATUS)
        if isinstance(status, str):
            self.terminal_status = status
        code = fields.get(metadata.EXIT_CODE)
        if type(code) is int:
            self.exit_code = code
        process_failed = status in (TerminalStatus.FAILED, TerminalStatus.TIMED_OUT, TerminalStatus.KILLED)
        if data.get('status') == 'failed' or process_failed or (type(code) is int and code != 0):
            self.failure_event = index

    @staticmethod
    def output_preview(data: CallUpdate) -> str:
        """

        Extract a short preview of the call's output from content or raw fields.

        """
        for block in data.get('content', [])[:4]:
            content = block.get('content')
            if isinstance(content, dict) and content.get('type') == 'text' and content.get('text'):
                return preview(cast(str, content['text']))
        raw = data.get('raw_output')
        if isinstance(raw, str):
            return preview(raw)
        if isinstance(raw, dict):
            for key in ('stderr', 'error', 'output', 'stdout', 'message'):
                value = raw.get(key)
                if isinstance(value, str) and value:
                    return preview(value)
        return ''

    def snapshot(self) -> dict[str, JsonValue]:
        """

        Render the action as a JSON-compatible dictionary.

        """
        return dict(
            call_id=self.call_id, turn=self.turn, first_event=self.first_event, last_event=self.last_event,
            title=self.title, kind=self.kind, status=self.status, command=self.command,
            tool_name=self.tool_name, terminal_id=self.terminal_id, terminal_status=self.terminal_status,
            failed=self.failure_event is not None, failure_event=self.failure_event, exit_code=self.exit_code,
            preview=self.result_preview, preview_event=self.preview_event,
        )


class ActivityIndex:
    """

    Ordered rows and latest entry for one activity filter.

    """

    def __init__(self) -> None:
        """

        Start with empty rows for every filter.

        """
        self.rows: dict[ActivityFilter, list[Action]] = {key: [] for key in ActivityFilter}
        self.latest: dict[ActivityFilter, Action] = {}
        self.failed_calls: set[int] = set()

    def update(self, action: Action, first: bool) -> None:
        """

        Track the action, adding rows and latest entries per filter.

        """
        if first:
            self.rows[ActivityFilter.ALL].append(action)
        self.latest[ActivityFilter.ALL] = action
        if action.failure_event is None:
            return
        if first or action.failure_event == action.last_event:
            self.latest[ActivityFilter.FAILURES] = action
            if action.first_event not in self.failed_calls:
                self.failed_calls.add(action.first_event)
                self.rows[ActivityFilter.FAILURES].append(action)


class Activity:
    """

    Tool-call activity of one run, indexed for inspection.

    """

    def __init__(self) -> None:
        """

        Start with no recorded calls or indexes.

        """
        self.calls: dict[tuple[int, str], Action] = {}
        self.all = ActivityIndex()
        self.by_tool: dict[str, ActivityIndex] = defaultdict(ActivityIndex)

    def record(self, event: dict[str, JsonValue], index: int) -> None:
        """

        Fold a tool-call event into the matching action and indexes.

        """
        if event['kind'] not in ('tool_call', 'tool_call_update'):
            return
        data = cast(CallUpdate, event['data'])
        turn = cast(int, event['turn'])
        call_id = data['tool_call_id']
        key = (turn, call_id)
        action = self.calls.get(key)
        first = action is None
        if action is None:
            action = self.calls[key] = Action(call_id, turn, index, index)
        unnamed = action.tool_name is None
        action.update(data, index)
        self.all.update(action, first)
        if action.tool_name is not None:
            self.by_tool[action.tool_name].update(action, unnamed)
