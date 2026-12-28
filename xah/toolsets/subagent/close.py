from xah.toolsets.subagent.base import AgentInput, Managed, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    """

    Identifier of the agent to shut down.

    """

    @property
    def title(self) -> str:
        """

        Projected title naming the agent to shut down.

        """
        return f'Close agent `{self.id}`'


class Close(Managed[Subagent], Input):
    """

    Stop the agent and release its conversation and results.

    """

    async def run(self) -> Summary:
        """

        Close the agent and remove it from the registry.

        """
        agent = self.controller
        await agent.close()
        self.registry.agents.remove(agent)
        return self.summary(agent)
