from functools import cached_property

import pytest
from corio import jsn
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah import classes
from xah.examples.m02.e08_projections import PreviewWorkshop
from xah.examples.m02.e10_composing import ComparisonHarness
from xah.examples.m05.e02_scope import ScopeChangeWorkshop
from xah.examples.m05.e03_mcp import StationWorkshop
from xah.examples.m05.e04_subharness import ReportWorkshop
from xah.examples.m05.e05_instructions import GuidedNotes
from xah.examples.m05.e06_hooks import HookWorkshop
from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry


def cell(code):
    return {0: DeltaToolCall(name='execute', json_args=jsn.to_json({'code': code}))}


async def lookup(messages, info):
    call = next((part for part in messages[-1].parts if isinstance(part, ToolReturnPart)), None)
    if call:
        yield str(call.content)
        return
    yield cell("tool.scoped_notes.scoped_recall(person='Quartz')")


async def connect(example, cwd, model):
    class Runtime(example, HarnessAcp):
        @classes
        def Providers(cls):
            return []

        @property
        def stock_models(self):
            return [model]

        @cached_property
        def session_store(self):
            return MemorySessionStore()

    client = BlackBoxHarness(adapter=Runtime(usage_reporters=UsageReporterRegistry()).acp_agent)
    await client.initialize()
    await client.new_session(cwd=str(cwd))
    return client


@pytest.mark.asyncio
async def test_station_temperature_over_acp(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])

    async def station(messages, info):
        returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if returns:
            yield f'The station reads {returns[-1].content} degrees Celsius.'
            return
        yield cell('print(tool.station_tools.station_temperature())')

    client = await connect(StationWorkshop, tmp_path, FunctionModel(stream_function=station))
    await client.prompt_text('Get a temperature reading.')
    assert '18' in ''.join(client.agent_messages())


@pytest.mark.asyncio
async def test_subharness_report_over_acp(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])

    async def report(messages, info):
        returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if returns:
            yield f'The report says {returns[-1].content}.'
            return
        prompt = next(part.content for part in messages[-1].parts if isinstance(part, UserPromptPart))
        if 'Celsius' in prompt:
            yield cell('print(tool.station_tools.station_temperature())')
            return
        yield cell('tool.reports.station_report()')

    client = await connect(ReportWorkshop, tmp_path, FunctionModel(stream_function=report))
    await client.prompt_text('Get a temperature report.')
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
async def test_scope_command_changes_next_lookup(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])

    async def record_then_read(messages, info):
        parts = messages[-1].parts
        for part in parts:
            if isinstance(part, ToolReturnPart):
                yield str(part.content)
                return
        prompt = next(part.content for part in parts if isinstance(part, UserPromptPart))
        if prompt == 'Record the sample fact.':
            yield cell('tool.samples.record_sample()')
            return
        yield cell("tool.scoped_notes.scoped_recall(person='Zed')")

    client = await connect(ScopeChangeWorkshop, tmp_path, FunctionModel(stream_function=record_then_read))
    await client.prompt_text('Record the sample fact.')
    assert 'Ari' in client.agent_messages()[-1]
    await client.prompt_text('Read the recorded sample.')
    assert 'collects postcards' not in client.agent_messages()[-1]
    await client.prompt_text('/everyone')
    await client.prompt_text('Read the recorded sample.')
    assert 'collects postcards' in client.agent_messages()[-1]


@pytest.mark.asyncio
async def test_projection_over_acp(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['workshop'])
    results = []
    before, after = 'Draft: June', 'Draft: July'
    code = f'tool.release_notes.preview_edit(before={before!r}, after={after!r})'

    async def preview(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                results.append(part.content)
                yield 'Preview received.'
                return
        tool, = info.function_tools
        assert set(tool.parameters_json_schema['properties']) == {'code'}
        yield cell(code)

    client = await connect(PreviewWorkshop, tmp_path, FunctionModel(stream_function=preview))
    await client.prompt_text('Compare the two drafts.')
    updates = client.tool_updates()
    starts = [u for u in updates if u.session_update == 'tool_call']
    cell_start, = [u for u in starts if u.raw_input == {'code': code}]
    preview_start, = [u for u in starts if u.raw_input == {'before': before, 'after': after}]
    progress = {u.tool_call_id: u for u in updates if u.session_update == 'tool_call_update'}

    cell_done = progress[cell_start.tool_call_id]
    assert cell_done.status == 'completed'
    source, = cell_start.content
    assert source.content.text == f'```python\n{code}\n```'
    completed_source, output = cell_done.content
    assert completed_source == source
    result, = results
    assert output.content.text == f'```text\n{result}\n```'
    assert 'changed=True' in result

    preview_done = progress[preview_start.tool_call_id]
    assert preview_done.status == 'completed'
    proposal, = preview_start.content
    assert proposal.content.text == f'```text\n{after}\n```'
    note, diff = preview_done.content
    assert note.type == 'content'
    assert (diff.type, diff.old_text, diff.new_text) == ('diff', before, after)
    assert diff.path == str(tmp_path / 'release-notes.txt')
    assert not (tmp_path / 'release-notes.txt').exists()


async def wildcard(messages, info):
    if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
        yield 'Lookup request handled.'
        return
    if any(isinstance(part, UserPromptPart) and 'Continue the original task from here.' in str(part.content) for part in messages[-1].parts):
        yield 'Summary saved.'
        return
    if any(isinstance(part, UserPromptPart) and part.content == 'Summarize the conversation.' for part in messages[-1].parts):
        yield cell("tool.context.compact(summary='The lookup was allowed once and declined once.')")
        return
    yield cell("tool.observed_facts.observed_age(user='*')")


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


@pytest.mark.asyncio
@pytest.mark.parametrize('ages, expected', [((50, 20), 'Maya'), ((15, 45), 'Leo'), ((30, 30), 'Tie')])
async def test_compose_facts_over_acp(tmp_path, monkeypatch, ages, expected):
    monkeypatch.setattr('sys.argv', ['workshop'])
    values = iter(ages)
    monkeypatch.setattr('xah.examples.m02.e01_tool.randint', lambda low, high: next(values))
    pets = []
    monkeypatch.setattr('xah.examples.m02.e04_subclassing.choice', lambda choices: pets.append('cat') or 'cat')

    async def compare(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                yield str(part.content)
                return
        yield cell("""facts = tool.facts
maya = facts.age_tool(user='Maya')
leo = facts.age_tool(user='Leo')
if maya.age == leo.age:
    print('Tie')
else:
    older = maya if maya.age > leo.age else leo
    print(facts.pet_tool(user=older.user))""")

    client = await connect(ComparisonHarness, tmp_path, FunctionModel(stream_function=compare))
    await client.prompt_text('Who is older, Maya or Leo, and what pet do they have?')
    reply = ''.join(client.agent_messages())
    assert expected in reply
    assert pets == ([] if expected == 'Tie' else ['cat'])
