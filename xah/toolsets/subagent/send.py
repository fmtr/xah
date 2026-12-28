from __future__ import annotations

from typing import TYPE_CHECKING

from xah.toolsets.subagent.base import AgentInput, Managed, Summary, Wait
from xah.toolsets.subagent.toolset import Subagent

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Input(AgentInput):
    """

    Message for the agent and how long to wait for its turn.

    """

    message: str
    wait: Wait = 5

    @property
    def title(self) -> str:
        """

        Projected title previewing the message.

        """
        return f'Send to agent `{self.id}` · {self.preview(self.message, limit=48)}'

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Message as a text block.

        """
        return [self.content_block(self.message)]


class Send(Managed[Subagent], Input):
    """

    Continue an idle agent's conversation or send an advertised slash command as the message.
    Wait for background completion feedback rather than polling.

    """

    async def run(self) -> Summary:
        """

        Submit the message to the addressed agent.

        """
        return await self.submit(self.controller, self.message, self.wait)
