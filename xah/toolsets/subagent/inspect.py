from enum import StrEnum, auto

from pydantic import Field, JsonValue
from pydantic_core import to_jsonable_python

from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds
from xah.toolsets.subagent.base import AgentInput, Managed
from xah.toolsets.subagent.configure import Configuration


class View(StrEnum):
    CONFIG = auto()
    HISTORY = auto()
    EVENTS = auto()


class Input(AgentInput):
    view: View = View.HISTORY
    cursor: int = Field(default=0, ge=0)

    @property
    def title(self):
        return f'Inspect agent `{self.id}` · {self.view}'


class AvailableOptions(Configuration):
    choices: dict[str, list[str | bool]]


class Page(Output):
    items: list[dict[str, JsonValue]]
    cursor: int
    total: int

    @property
    def title(self):
        return f'{self.request.input.title} · {self.cursor}/{self.total}'


class Inspect(Managed, Input):
    """

    Inspect configuration, conversation history or recorded events, ten entries per page.

    """

    KIND = Kinds.READ

    async def run(self) -> AvailableOptions | Page:
        agent = self.controller
        if self.view == View.CONFIG:
            values = {item.id: item.current_value for item in agent.config}
            choices = {}
            for item in agent.config:
                if item.type == 'select':
                    choices[item.id] = [choice.value for choice in item.options]
                else:
                    choices[item.id] = [False, True]
            return AvailableOptions(options=values, choices=choices)
        items = agent.events if self.view == View.EVENTS else agent.turns
        page = items[self.cursor:self.cursor + 10]
        return Page(items=to_jsonable_python(page), cursor=self.cursor + len(page), total=len(items))
