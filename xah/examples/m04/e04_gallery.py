import base64
import io
import math
import wave
from uuid import uuid4

from acp import schema
from corio import strings
from pydantic_acp import SlashCommandResult
from pydantic_settings import CliSubCommand

from xah import classes
from xah.commands.base import Command
from xah.examples.m04.e03_recall import RecallWorkshop


class Messages(Command):
    """Preview Markdown, an inline image, audio and two kinds of resource."""

    @property
    def tone(self):
        stream = io.BytesIO()
        with wave.open(stream, 'wb') as wav:
            wav.setparams((1, 1, 8000, 0, 'NONE', 'not compressed'))
            samples = bytes(round(128 + 16 * math.sin(i * math.tau * 440 / 8000)) for i in range(2000))
            wav.writeframes(samples)
        return base64.b64encode(stream.getvalue()).decode('ascii')

    @property
    def updates(self):
        uri = 'demo://gallery/sample.txt'
        image = b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><circle cx="32" cy="32" r="30" fill="teal"/></svg>'
        resource = schema.TextResourceContents(uri=uri, text='A tiny embedded document.', mime_type='text/plain')
        blocks = [
            schema.TextContentBlock(type='text', text='**Message samples:** teal circle, quarter-second tone, resource link, embedded text.'),
            schema.ImageContentBlock(type='image', mime_type='image/svg+xml', data=base64.b64encode(image).decode('ascii')),
            schema.AudioContentBlock(type='audio', mime_type='audio/wav', data=self.tone),
            schema.ResourceContentBlock(type='resource_link', uri=uri, name='Sample resource (demo URI)'),
            schema.EmbeddedResourceContentBlock(type='resource', resource=resource),
        ]
        return [schema.AgentMessageChunk(session_update='agent_message_chunk', content=block) for block in blocks]

    async def run(self):
        return SlashCommandResult(updates=self.updates)


class Card(Command):
    """Preview a tool card with structured details and a file diff."""

    @property
    def updates(self):
        call_id = f'demo-{uuid4().hex}'
        start = schema.ToolCallStart(session_update='tool_call', tool_call_id=call_id, kind='edit',
                                     title='Demo: preview a colour change', status='in_progress',
                                     raw_input={'colour': 'teal'})
        text = schema.TextContentBlock(type='text', text='Preview only; no file was changed.')
        details = schema.ContentToolCallContent(type='content', content=text)
        diff = schema.FileEditToolCallContent(type='diff', path='/demo/palette.txt', old_text='blue', new_text='teal')
        done = schema.ToolCallProgress(session_update='tool_call_update', tool_call_id=call_id,
                                       status='completed', content=[details, diff], raw_output={'changed': False})
        return [start, done]

    async def run(self):
        return SlashCommandResult(updates=self.updates)


class All(Command):
    """Show all gallery samples in one response."""

    async def run(self):
        updates = [*Messages().updates, *Card().updates]
        return SlashCommandResult(updates=updates, text='End of gallery — this line is a plain slash result.')


class Demo(Command):
    """Browse slash-command output examples in this ACP client."""

    messages: CliSubCommand[Messages]
    card: CliSubCommand[Card]
    all: CliSubCommand[All]

    async def run(self):
        result = await self.run_subs()
        if result.ran:
            return result.result
        menu = strings.trim('''
            **Slash output gallery**
            - `/demo messages` — formatted text, inline image, audio, resource link and embedded document.
            - `/demo card` — tool title, status, raw input/output, details and diff.
            - `/demo all` — every sample together, followed by a plain text result.

            Rendering depends on your client. Terminal views need a live terminal; this demo does not start one, impersonate a user or change session metadata.
        ''')
        return SlashCommandResult(text=menu)


class GalleryWorkshop(RecallWorkshop):
    @classes
    def Commands(cls):
        return [*RecallWorkshop.Commands, Demo]


if __name__ == '__main__':
    GalleryWorkshop.launch()
