from xah.toolsets.subagent.base import Managed


class Close(Managed):
    """

    Stop the agent and release its conversation and results.

    """

    async def run(self):
        agent = self.controller
        await agent.close()
        self.registry.agents.remove(agent)
        return self.id
