from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.tool import AuditionTool, SessionInput


class CloseInput(SessionInput):
    @property
    def title(self):
        return f'Close audition {self.id}'

    @property
    def detail(self):
        return 'Stop the application and discard queued turns. Keep the workspace and transcript.'


class Close(AuditionTool, CloseInput):
    """

    Discard queued turns and stop the application. Workspace and transcript remain available.

    """

    async def run(self):
        await self.controller.close()
        result = self.controller.identity
        details = AuditionOutput.evidence(result)
        return AuditionOutput(result=result, outcome=result['status'], details=details)
