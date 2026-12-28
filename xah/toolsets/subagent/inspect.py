from enum import StrEnum, auto

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry

from xah.harness.controller.activity import ActivityFilter, ActivityIndex, preview
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds
from xah.toolsets.subagent.base import AgentInput, Managed
from xah.toolsets.subagent.configure import Configuration
from xah.toolsets.subagent.toolset import Subagent


class View(StrEnum):
    """

    Kind of subagent detail returned by Inspect.

    """

    COMMANDS = auto()
    CONFIG = auto()
    HISTORY = auto()
    EVENTS = auto()
    ACTIVITY = auto()
    PENDING = auto()


class Input(AgentInput):
    """

    View to inspect, with paging and activity filtering options.

    """

    view: View = View.HISTORY
    cursor: int | None = Field(default=None, ge=0, description='Next offset; omit to start at the beginning.')
    tail: bool = Field(default=False, description='With no cursor, return the last page in one read.')
    tool_name: str | None = Field(default=None, description='Exact activity tool ID, e.g. python.test or shell.run.')
    activity_filter: ActivityFilter = Field(default=ActivityFilter.ALL, description='Filter activity rows only.')
    limit: int = Field(default=10, ge=1, le=10, description='Max entries; use 1 to read a large raw event.')

    @property
    def title(self) -> str:
        """

        Projected title naming the agent and view.

        """
        return f'Inspect agent `{self.id}` · {self.view}'


class AvailableOptions(Configuration):
    """

    Current configuration values with the choices each option accepts.

    """

    choices: Exposed[dict[str, list[str | bool]]]


class Page(Output):
    """

    One page of entries with the offset needed to read the next page.

    """

    items: Exposed[list[dict[str, JsonValue]]]
    start: Exposed[int]
    cursor: Exposed[int]
    total: Exposed[int]

    @property
    def title(self) -> str:
        """

        Input title with the paging offset and total.

        """
        return f'{self.request.input.title} · {self.cursor}/{self.total}'


class ActivityPage(Page):
    """

    Page of activity rows plus snapshots of the latest action and failure.

    """

    latest_action: Exposed[dict[str, JsonValue] | None]
    latest_failure: Exposed[dict[str, JsonValue] | None]

    @property
    def title(self) -> str:
        """

        Input title extended with the latest action and status.

        """
        title = self.request.input.title
        if self.latest_action is None:
            return title
        action = self.latest_action['title'] or self.latest_action['call_id']
        status = self.latest_action['status']
        terminal = self.latest_action['terminal_status']
        if terminal:
            status = f'{status} · process {terminal}'
        if status:
            return f'{title} · {action} · {status}'
        return f'{title} · {action}'


class Inspect(Managed[Subagent], Input):
    """

    Inspect commands, permissions, configuration, turn history, raw events, or tool activity.
    Activity pairs call starts and updates and highlights recent actions and failures.
    Use tail=True without a cursor for the last page in one read. Use Result for answers.

    """

    KIND = Kinds.READ

    async def run(self) -> AvailableOptions | Page | ActivityPage:
        """

        Return the requested view as a page or configuration snapshot.

        """
        agent = self.controller
        if self.view == View.CONFIG:
            values = {item.id: item.current_value for item in agent.config}
            choices: dict[str, list[str | bool]] = {}
            for item in agent.config:
                if item.type == 'select':
                    choices[item.id] = [choice.value for choice in item.options]
                else:
                    choices[item.id] = [False, True]
            return AvailableOptions(options=values, choices=choices)
        if self.tail and self.cursor is not None:
            raise ModelRetry('Use either tail or cursor, not both.')
        if self.view == View.ACTIVITY:
            index = agent.activity
            activity = index.all if self.tool_name is None else index.by_tool.get(self.tool_name, ActivityIndex())
            rows = activity.rows[self.activity_filter]
            start = self.page_start(len(rows))
            items = [row.snapshot() for row in rows[start:start + self.limit]]
            latest = {key: row.snapshot() for key, row in activity.latest.items()}
            return ActivityPage(
                items=items, start=start, cursor=start + len(items), total=len(rows),
                latest_action=latest.get(ActivityFilter.ALL),
                latest_failure=latest.get(ActivityFilter.FAILURES),
            )
        if self.view == View.COMMANDS:
            items = agent.commands
        elif self.view == View.PENDING:
            items = [
                dict(request_id=key, **permission.details)
                for key, permission in agent.pending.items() if not permission.answer.done()
            ]
        elif self.view == View.EVENTS:
            items = agent.events
        else:
            start = self.page_start(len(agent.turns))
            turns = agent.turns[start:start + self.limit]
            items = [
                dict(number=turn.number, message=preview(turn.message), status=turn.status, error=preview(turn.error))
                for turn in turns
            ]
            return Page(items=items, start=start, cursor=start + len(items), total=len(agent.turns))
        start = self.page_start(len(items))
        page = items[start:start + self.limit]
        return Page(items=page, start=start, cursor=start + len(page), total=len(items))

    def page_start(self, total: int) -> int:
        """

        Resolve the first row for tail or cursor paging.

        """
        if self.tail:
            return max(0, total - self.limit)
        return min(self.cursor or 0, total)
