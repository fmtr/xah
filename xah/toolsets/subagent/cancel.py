from xah.toolsets.subagent.base import AgentInput, Managed, Summary


class Input(AgentInput):
    @property
    def title(self) -> str:
        return f'Cancel turn for agent `{self.id}`'


class Cancel(Managed, Input):
    """

    Interrupt the active turn without closing the session.

    """

    async def run(self) -> Summary:
        await self.controller.cancel()
        return self.summary(self.controller)
