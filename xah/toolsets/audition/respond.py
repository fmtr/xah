from xah.toolsets.audition.tool import AuditionTool


class Respond(AuditionTool):
    """

    Answer a pending permission by request number and exact option_id. Omit option_id to dismiss.

    """

    request: int
    option_id: str | None = None

    async def run(self):
        self.controller.respond(self.request, self.option_id)
        return self.controller.summary()
