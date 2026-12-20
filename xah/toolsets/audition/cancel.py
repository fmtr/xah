from xah.toolsets.audition.tool import AuditionTool


class Cancel(AuditionTool):
    """

    Request ACP cancellation of the active turn only. Queued messages continue; inspect for completion.

    """

    async def run(self):
        return await self.controller.cancel()
