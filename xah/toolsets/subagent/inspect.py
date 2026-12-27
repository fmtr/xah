from enum import StrEnum, auto

from pydantic import Field, JsonValue
from pydantic_core import to_jsonable_python

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds
from xah.toolsets.subagent.base import AgentInput, Managed
from xah.toolsets.subagent.configure import Configuration
from xah.toolsets.subagent.toolset import Subagent


class View(StrEnum):
    COMMANDS = auto()
    CONFIG = auto()
    HISTORY = auto()
    EVENTS = auto()
    PENDING = auto()


class Input(AgentInput):
    view: View = View.HISTORY
    cursor: int = Field(default=0, ge=0)

    @property
    def title(self) -> str:
        return f'Inspect agent `{self.id}` · {self.view}'


class AvailableOptions(Configuration):
    choices: Exposed[dict[str, list[str | bool]]]


class Page(Output):
    items: Exposed[list[dict[str, JsonValue]]]
    cursor: Exposed[int]
    total: Exposed[int]

    @property
    def title(self) -> str:
        return f'{self.request.input.title} · {self.cursor}/{self.total}'


class Inspect(Managed[Subagent], Input):
    """

    Inspect advertised slash commands, pending permissions, configuration, conversation history
    or recorded events, ten entries per page. Use Send to run a command.

    """

    KIND = Kinds.READ

    async def run(self) -> AvailableOptions | Page:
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
        if self.view == View.COMMANDS:
            items = agent.commands
        elif self.view == View.PENDING:
            items = [
                dict(request_id=key, **permission.details)
                for key, permission in agent.pending.items() if not permission.answer.done()
            ]
        else:
            items = agent.events if self.view == View.EVENTS else agent.turns
        page = items[self.cursor:self.cursor + 10]
        return Page(items=to_jsonable_python(page), cursor=self.cursor + len(page), total=len(items))
