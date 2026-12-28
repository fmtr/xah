from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.subagent.base import AgentTool, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(InputBase):
    """

    Marker input for listing subagents.

    """

    @property
    def title(self) -> str:
        """

        Projected title for the listing call.

        """
        return 'List subagents'


class StatusOutput(Output):
    """

    Projection listing every active subagent session.

    """

    agents: Exposed[list[Summary]]

    @property
    def title(self) -> str:
        """

        Projected title with the session count.

        """
        return f'Subagents · {len(self.agents)}'


class Status(AgentTool[Subagent], Input):
    """

    List active sessions and their most recent turn statuses.
    Use Inspect view=activity to see what a session is doing.

    """

    async def run(self) -> StatusOutput:
        """

        Summarize every registered agent.

        """
        return StatusOutput(agents=[self.summary(agent) for agent in self.registry.agents])
