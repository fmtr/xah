from enum import StrEnum, auto

from pydantic import Field
from pydantic_core import to_json

from xah.toolsets.subagent.base import Managed


class View(StrEnum):
    CONFIG = auto()
    HISTORY = auto()
    EVENTS = auto()


class Inspect(Managed):
    """

    Inspect configuration, conversation history or recorded events, ten entries per page.

    """

    view: View = View.HISTORY
    cursor: int = Field(default=0, ge=0)

    async def run(self):
        agent = self.controller
        if self.view == View.CONFIG:
            return to_json(agent.config).decode()
        items = agent.events if self.view == View.EVENTS else agent.turns
        page = items[self.cursor:self.cursor + 10]
        return to_json(dict(items=page, cursor=self.cursor + len(page), total=len(items))).decode()
