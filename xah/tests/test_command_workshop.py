import sys
from functools import cached_property

import pytest
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah import classes
from xah.examples.m04.e04_gallery import GalleryWorkshop
from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry


async def respond(messages, info):
    for part in messages[-1].parts:
        if isinstance(part, ToolReturnPart):
            yield str(part.content)
            return
    yield {0: DeltaToolCall(name='execute', json_args='{"code": "tool.notebook_tools.recall(person=\'Sample One\')"}')}


class OfflineWorkshop(GalleryWorkshop, HarnessAcp):
    @classes
    def Providers(cls):
        return []

    @property
    def stock_models(self):
        return [FunctionModel(stream_function=respond)]

    @cached_property
    def session_store(self):
        return MemorySessionStore()


@pytest.mark.asyncio
async def test_workshop_dispatch_and_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['workshop'])
    workshop = OfflineWorkshop(usage_reporters=UsageReporterRegistry())
    client = BlackBoxHarness(adapter=workshop.acp_agent)
    await client.initialize()
    first = await client.new_session(cwd=str(tmp_path))

    async def send(prompt):
        start = len(client.agent_messages())
        await client.prompt_text(prompt)
        reply = ''.join(client.agent_messages()[start:])
        print(prompt, reply, sep='\n')
        return reply

    assert 'notebook_tools.recall' in await send('/facts --limit 1')
    assert '--limit' in await send('/facts --help')
    assert 'banana' in await send('/facts --limit banana')
    assert '--fact' in await send('/people add --help')
    assert 'Sample One' in await send('/people add --name="Sample One" --fact="silver token"')
    assert 'silver token' in await send('Look up the recorded fact.')
    assert any(update.status == 'completed' for update in client.tool_updates(session_id=first.session_id))
    await client.new_session(cwd=str(tmp_path))
    reply = await send('Look up the recorded fact.')
    assert 'fact=None' in reply
    assert 'silver token' not in reply
