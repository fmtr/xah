from xah.toolsets.audition.output import AuditionOutput
from xah.toolsets.audition.tool import AuditionTool, SessionInput, Wait


class PromptInput(SessionInput):
    message: str
    wait: Wait = 20

    @property
    def title(self):
        preview = self.preview(self.message, limit=64)
        message = self.inline_code(preview)
        return f'Prompt {self.id}: {message}'

    @property
    def detail(self):
        return self.code_block(self.message[:2000], language='text')


class Prompt(AuditionTool, PromptInput):
    """

    Continue the conversation. Busy sessions queue FIFO. Wait for this turn, permission or timeout.

    """

    async def run(self):
        result = await self.controller.submit(self.message, self.wait)
        return AuditionOutput.summary(result)
