from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry
from pydantic_core import to_jsonable_python

from xah.harness.controller.status import Status
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.subagent.base import AgentInput, Managed
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    """

    Agent whose turn output is requested and which turn to read.

    """

    turn: int | None = Field(default=None, ge=1)

    @property
    def title(self) -> str:
        """

        Projected title naming the addressed agent.

        """
        return f'Result for agent `{self.id}`'


class ResultOutput(Output):
    """

    Output captured for one completed subagent turn.

    """

    turn: Exposed[int]
    output: Exposed[JsonValue]

    @property
    def title(self) -> str:
        """

        Input title with the returned turn number.

        """
        return f'{self.request.input.title} · turn {self.turn}'


class Result(Managed[Subagent], Input):
    """

    Fetch the reply of a completed turn, defaulting to the latest completed turn.
    Turn completion does not establish that the reply is valid or that the assignment is done.

    """

    async def run(self) -> ResultOutput:
        """

        Return the newest completed turn, or the requested one.

        """
        for turn in reversed(self.controller.turns):
            if self.turn is not None and turn.number != self.turn:
                continue
            if turn.status == Status.COMPLETED:
                return ResultOutput(turn=turn.number, output=to_jsonable_python(turn.output))
        raise ModelRetry('No matching completed turn.')
