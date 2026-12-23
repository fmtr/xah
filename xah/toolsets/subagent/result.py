from pydantic import Field
from pydantic_ai import ModelRetry
from pydantic_core import to_json

from xah.toolsets.audition.status import Status
from xah.toolsets.subagent.base import Managed


class Result(Managed):
    """

    Fetch a completed turn's result, defaulting to the latest completed turn.

    """

    turn: int | None = Field(default=None, ge=1)

    async def run(self):
        for turn in reversed(self.controller.turns):
            if self.turn is not None and turn.number != self.turn:
                continue
            if turn.status == Status.COMPLETED:
                return to_json(dict(turn=turn.number, output=turn.output)).decode()
        raise ModelRetry('No matching completed turn.')
