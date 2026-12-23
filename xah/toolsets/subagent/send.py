from xah.toolsets.subagent.base import Managed, Wait


class Send(Managed):
    """

    Continue an idle agent's conversation. Wait for background completion feedback rather than polling.

    """

    message: str
    wait: Wait = 5

    async def run(self):
        return await self.submit(self.controller, self.message, self.wait)
