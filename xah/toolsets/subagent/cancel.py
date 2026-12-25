from xah.toolsets.subagent.base import AgentInput, Managed, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    @property
    def title(self) -> str:
        return f'Cancel turn for agent `{self.id}`'


class Cancel(Managed[Subagent], Input):
    """

    Interrupt the active turn without closing the session.

    """

    async def run(self) -> Summary:
        await self.controller.cancel()
        return self.summary(self.controller)
