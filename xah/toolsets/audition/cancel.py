from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.tool import AuditionTool, SessionInput


class CancelInput(SessionInput):
    @property
    def title(self):
        return f'Cancel active turn in {self.id}'

    @property
    def detail(self):
        return 'Interrupt the current turn only. Queued prompts will still run.'


class Cancel(AuditionTool, CancelInput):
    """

    Request ACP cancellation of the active turn only. Queued messages continue; inspect for completion.

    """

    async def run(self):
        result = await self.controller.cancel()
        return AuditionOutput.summary(result)
