from functools import cached_property

import pytest
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import UserPromptPart
from pydantic_ai.models.function import FunctionModel

from xah import classes
from xah.constants import HARNESS_FEEDBACK
from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry


@pytest.mark.asyncio
async def test_notification_framing(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['xah'])
    requests = []

    async def report(messages, info):
        requests.append([part.content for part in messages[-1].parts if isinstance(part, UserPromptPart)])
        if len(requests) == 2:
            await deps.notify('late-42')
        yield 'ok'

    class Probe(HarnessAcp):
        @classes
        def Providers(cls):
            return []

        @classes
        def Toolsets(cls):
            return []

        @property
        def stock_models(self):
            return [FunctionModel(stream_function=report, model_name='synthetic')]

        @cached_property
        def session_store(self):
            return MemorySessionStore()

    root = Probe(usage_reporters=UsageReporterRegistry())
    client = BlackBoxHarness(adapter=root.acp_agent)
    await client.initialize()
    session = await client.new_session(cwd=str(tmp_path))
    runtime = root.agent_source.session_id[session.session_id]
    deps = runtime.deps
    try:
        await client.prompt_text('hello')
        await deps.notify('idle-41')
        await client.prompt_text('idle-41')
        for index, token in [(1, 'idle-41'), (2, 'late-42')]:
            part, = [text for text in requests[index] if token in text]
            assert part.startswith('<system>') and part.endswith('</system>')
            assert HARNESS_FEEDBACK in part
        assert 'idle-41' in requests[3]
    finally:
        await root.agent_source.close_session(runtime.session)
