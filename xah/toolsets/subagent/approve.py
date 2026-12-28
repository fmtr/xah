from pydantic import Field

from xah.toolsets.subagent.base import AgentInput, Managed, Summary
from xah.toolsets.subagent.toolset import Subagent


class Input(AgentInput):
    """

    Permission request to answer and the option chosen for it.

    """

    request_id: int = Field(ge=1)
    option_id: str | None = None

    @property
    def title(self) -> str:
        """

        Projected title naming the request and agent.

        """
        return f'Answer permission #{self.request_id} for agent `{self.id}`'


class Approve(Managed[Subagent], Input):
    """

    Answer a pending permission from Inspect view=pending. Select an advertised option_id
    to allow or reject the operation, or omit option_id to dismiss without granting.

    """

    async def run(self) -> Summary:
        """

        Answer the pending permission and summarize the agent.

        """
        agent = self.controller
        agent.respond(self.request_id, self.option_id)
        return self.summary(agent)
