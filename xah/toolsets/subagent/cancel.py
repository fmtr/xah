from xah.toolsets.subagent.base import AgentInput, Managed, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    """

    Identifier of the agent whose active turn is interrupted.

    """

    @property
    def title(self) -> str:
        """

        Projected title naming the interrupted agent.

        """
        return f'Cancel turn for agent `{self.id}`'


class Cancel(Managed[Subagent], Input):
    """

    Interrupt the active turn without closing the session.

    """

    async def run(self) -> Summary:
        """

        Interrupt the active turn and summarize the agent.

        """
        await self.controller.cancel()
        return self.summary(self.controller)
