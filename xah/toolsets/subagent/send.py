from xah.toolsets.subagent.base import AgentInput, Managed, Summary, Wait


class Input(AgentInput):
    message: str
    wait: Wait = 5

    @property
    def title(self):
        return f'Send to agent `{self.id}` · {self.preview(self.message, limit=48)}'

    @property
    def content(self):
        return [self.content_block(self.message)]


class Send(Managed, Input):
    """

    Continue an idle agent's conversation or send an advertised slash command as the message.
    Wait for background completion feedback rather than polling.

    """

    async def run(self) -> Summary:
        return await self.submit(self.controller, self.message, self.wait)
