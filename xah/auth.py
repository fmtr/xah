import asyncio
from dataclasses import dataclass, field
from functools import cached_property
from uuid import uuid4

from acp import schema
from pydantic_acp import AcpSessionContext


@dataclass
class AuthCard:
    session: AcpSessionContext
    name: str
    id: str = field(default_factory=lambda: uuid4().hex)

    async def open(self):
        update = schema.ToolCallStart(session_update='tool_call', tool_call_id=self.id,
                                      title=f'{self.name}: checking sign-in', status='in_progress', kind='other')
        await self.session.emit_update(update)

    async def update(self, status, message, *, transient=False):
        text = schema.TextContentBlock(type='text', text=message)
        content = schema.ContentToolCallContent(type='content', content=text)
        update = schema.ToolCallProgress(session_update='tool_call_update', tool_call_id=self.id,
                                         title=f'{self.name}: sign-in', status=status, content=[content])
        if transient:
            # The one-time sign-in URL belongs in the client, not the persisted transcript.
            await self.session.client.session_update(session_id=self.session.session_id, update=update)
            return
        await self.session.emit_update(update)


class AuthTarget:
    async def on_connected(self, deps):
        return 'Connected.'

    async def connected(self) -> bool:
        raise NotImplementedError

    async def login(self, show_url):
        raise NotImplementedError

    @cached_property
    def auth_flow(self):
        return AuthFlow(self)


class AuthFlow:
    def __init__(self, target):
        self.target = target
        self.task = None
        self.failure = None

    async def status(self):
        if self.task and not self.task.done():
            return 'Login pending.'
        if self.failure:
            return self.failure
        if await self.target.connected():
            return 'Connected.'
        return 'Not connected.'

    async def start(self, card, deps):
        if self.task and not self.task.done():
            return 'Sign-in is already in progress. See the open sign-in card.'
        self.failure = None
        self.task = asyncio.create_task(self.run(card, deps))
        return None

    async def run(self, card, deps):
        await card.open()
        stage = 'Sign-in failed'
        try:
            await self.sign_in(card)
            stage = 'Signed in, but the catalogue refresh failed'
            message = await self.target.on_connected(deps)
        except Exception as error:
            self.failure = f'{stage} ({type(error).__name__}).'
            await card.update('failed', self.failure)
            return
        await card.update('completed', message)

    async def sign_in(self, card):
        link = asyncio.get_running_loop().create_future()
        login = asyncio.create_task(self.target.login(link.set_result))
        try:
            await asyncio.wait((link, login), return_when=asyncio.FIRST_COMPLETED)
            if link.done() and not login.done():
                message = f'[Open the sign-in page]({link.result()}) in your browser. This card will update when you finish.'
                await card.update('in_progress', message, transient=True)
            await login
        finally:
            login.cancel()
