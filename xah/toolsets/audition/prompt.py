from xah.toolsets.audition.tool import AuditionTool, Wait


class Prompt(AuditionTool):
    """

    Continue the conversation. Busy sessions queue FIFO. Wait for this turn, permission or timeout.

    """

    message: str
    wait: Wait = 20

    async def run(self):
        return await self.controller.submit(self.message, self.wait)
