from functools import cached_property

import pytest
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from xah import classes
from xah.examples.m02.e08_projections import PreviewWorkshop
from xah.examples.m05.e02_activation import ActivationWorkshop
from xah.examples.m05.e03_mcp import StationWorkshop
from xah.examples.m05.e04_subharness import ReportWorkshop
from xah.examples.m05.e05_instructions import GuidedNotes
from xah.examples.m05.e06_hooks import HookWorkshop
from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry


async def lookup(messages, info):
    call = next((part for part in messages[-1].parts if isinstance(part, ToolReturnPart)), None)
    if call:
        yield str(call.content)
        return
    yield {0: DeltaToolCall(name='ScopedNotes-ScopedRecall', json_args='{"person":"Quartz"}')}


async def connect(example, cwd, model=None):
    class Runtime(example, HarnessAcp):
        @classes
        def Providers(cls):
            return []

        @property
        def stock_models(self):
            return [model or TestModel()]

        @cached_property
        def session_store(self):
            return MemorySessionStore()

    client = BlackBoxHarness(adapter=Runtime(usage_reporters=UsageReporterRegistry()).acp_agent)
    await client.initialize()
    await client.new_session(cwd=str(cwd))
    return client


@pytest.mark.asyncio
@pytest.mark.parametrize('example', [StationWorkshop, ReportWorkshop])
async def test_station_report_over_acp(example, tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    client = await connect(example, tmp_path)
    await client.prompt_text('Get a temperature reading.')
    assert '18' in ''.join(client.agent_messages())


@pytest.mark.asyncio
async def test_notebook_option_changes_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    client = await connect(GuidedNotes, tmp_path, FunctionModel(stream_function=lookup))
    await client.prompt_text('/people add --name="Second" --fact="violet token"')
    await client.prompt_text('Look up a fact.')
    assert 'violet token' not in client.agent_messages()[-1]
    await client.set_config_option('ScopedNotes/Scope', 'everyone')
    await client.prompt_text('Look up a fact.')
    assert 'violet token' in client.agent_messages()[-1]


@pytest.mark.asyncio
async def test_activation_over_acp(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    async def record_then_read(messages, info):
        parts = messages[-1].parts
        for part in parts:
            if isinstance(part, ToolReturnPart):
                yield str(part.content)
                return
        prompt = next(part.content for part in parts if isinstance(part, UserPromptPart))
        if prompt == 'Record the sample fact.':
            yield {0: DeltaToolCall(name='Samples-RecordSample', json_args='{}')}
            return
        yield {0: DeltaToolCall(name='ScopedNotes-ScopedRecall', json_args='{"person":"Ari"}')}

    client = await connect(ActivationWorkshop, tmp_path, FunctionModel(stream_function=record_then_read))
    await client.prompt_text('/opennotebook')
    assert 'Notebook enabled.' in client.agent_messages()[-1]
    await client.prompt_text('Record the sample fact.')
    await client.prompt_text('Read the recorded sample.')
    replies = ''.join(client.agent_messages())
    assert 'Sample saved.' in replies
    assert 'collects postcards' in replies


@pytest.mark.asyncio
async def test_projection_over_acp(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    results = []

    async def preview(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                results.append(part.content)
                yield 'Preview received.'
                return
        tool, = info.function_tools
        assert set(tool.parameters_json_schema['properties']) == {'before', 'after'}
        yield {0: DeltaToolCall(name=tool.name, json_args='{"before":"Draft: June","after":"Draft: July"}')}

    client = await connect(PreviewWorkshop, tmp_path, FunctionModel(stream_function=preview))
    await client.prompt_text('Compare the two drafts.')
    start, done = client.tool_updates()
    proposal, = start.content
    assert '```text\nDraft: July\n```' in proposal.content.text
    assert done.status == 'completed'
    note, diff = done.content
    assert note.type == 'content'
    assert (diff.type, diff.old_text, diff.new_text) == ('diff', 'Draft: June', 'Draft: July')
    assert diff.path == str(tmp_path / 'release-notes.txt')
    assert len(results) == 1 and isinstance(results[0], str)
    assert not (tmp_path / 'release-notes.txt').exists()


async def wildcard(messages, info):
    if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
        yield 'Lookup request handled.'
        return
    if any(isinstance(part, UserPromptPart) and 'Continue the original task from here.' in str(part.content) for part in messages[-1].parts):
        yield 'Summary saved.'
        return
    if any(isinstance(part, UserPromptPart) and part.content == 'Summarize the conversation.' for part in messages[-1].parts):
        yield {0: DeltaToolCall(name='Context-Compact', json_args='{"summary":"The lookup was allowed once and declined once."}')}
        return
    yield {0: DeltaToolCall(name='ObservedFacts-ObservedAge', json_args='{"user":"*"}')}


@pytest.mark.asyncio
async def test_decision_hooks_record_both_choices(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    client = await connect(HookWorkshop, tmp_path, FunctionModel(stream_function=wildcard))
    for choice in ('allow_once', 'reject_once'):
        client.queue_permission_selected(choice)
        await client.prompt_text('Look up the wildcard.')
    await client.prompt_text('/decisions')
    assert 'allowed, declined' in client.agent_messages()[-1]
    assert len(client.permission_requests()) == 2
    await client.prompt_text('Summarize the conversation.')
    await client.prompt_text('/decisions')
    assert 'allowed, declined' in client.agent_messages()[-1]
    assert 'Latest: none.' in client.agent_messages()[-1]
