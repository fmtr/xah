from xah.toolsets.audition.tool import AuditionTool


class Close(AuditionTool):
    """

    Discard queued turns and stop the application. Workspace and transcript remain available.

    """

    async def run(self):
        await self.controller.close()
        return self.controller.identity
