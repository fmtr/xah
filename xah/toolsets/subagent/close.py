from xah.toolsets.subagent.base import AgentInput, Managed, Summary


class Input(AgentInput):
    @property
    def title(self) -> str:
        return f'Close agent `{self.id}`'


class Close(Managed, Input):
    """

    Stop the agent and release its conversation and results.

    """

    async def run(self) -> Summary:
        agent = self.controller
        await agent.close()
        self.registry.agents.remove(agent)
        return self.summary(agent)
