from pydantic_core import to_json

from xah.toolsets.subagent.base import AgentTool


class Status(AgentTool):
    """

    List active sessions and their most recent turn statuses.

    """

    async def run(self):
        summaries = [self.summary(agent) for agent in self.registry.agents]
        return to_json(summaries).decode()
