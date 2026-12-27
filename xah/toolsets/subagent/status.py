from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.subagent.base import AgentTool, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(InputBase):
    @property
    def title(self) -> str:
        return 'List subagents'


class StatusOutput(Output):
    agents: Exposed[list[Summary]]

    @property
    def title(self) -> str:
        return f'Subagents · {len(self.agents)}'


class Status(AgentTool[Subagent], Input):
    """

    List active sessions and their most recent turn statuses.
    Use Inspect view=activity to see what a session is doing.

    """

    async def run(self) -> StatusOutput:
        return StatusOutput(agents=[self.summary(agent) for agent in self.registry.agents])
