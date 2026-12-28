from functools import cached_property

import pytest
from acp.schema import ToolCallProgress, ToolCallStart
from corio import Path, jsn, strings
from pydantic_acp import BlackBoxHarness, MemorySessionStore
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from xah.class_collections import classes
from xah.harness.base import HarnessAcp
from xah.server.acp.usage import UsageReporterRegistry
from xah.toolsets.skills.toolset import Skills


@pytest.mark.asyncio
async def test_acp_projects_cell_source_and_skill_load_outcomes(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.argv', ['xah'])
    first, second = 'sample-format-61a4', 'sample-review-92bc'
    first_body, second_body = 'FORMAT-BODY-61A4', 'REVIEW-BODY-92BC'
    for key, body in [(first, first_body), (second, second_body)]:
        skill_dir = Path(tmp_path) / '.agents' / 'skills' / key
        skill_dir.mkdir(parents=True)
        (skill_dir / 'SKILL.md').write_text(strings.trim(f"""
            ---
            name: {key}
            description: Synthetic guidance.
            ---
            {body}
        """))

    code = (
        'catalog = tool.skills.list()\n'
        f'initial = tool.skills.load(skill_ids={[first]!r})\n'
        f'mixed = tool.skills.load(skill_ids={[first, second, second]!r})\n'
        f'repeated = tool.skills.load(skill_ids={[second]!r})\n'
        'if True:\n'
        '    # ``` embedded fence\n'
        '    print(mixed)\n'
        '\n'
        '    print(repeated)\n'
        '    print("# CELL-FINISHED-2C13 **literal** ```")\n'
    )

    async def respond(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                yield part.content
                return
        yield {0: DeltaToolCall(name='execute', json_args=jsn.to_json({'code': code}))}

    class Runtime(HarnessAcp):
        @classes
        def Toolsets(cls):
            return [Skills]

        @classes
        def Providers(cls):
            return []

        @property
        def stock_models(self):
            return [FunctionModel(stream_function=respond)]

        @cached_property
        def session_store(self):
            return MemorySessionStore()

    runtime = Runtime(usage_reporters=UsageReporterRegistry())
    client = BlackBoxHarness(adapter=runtime.acp_agent)
    await client.initialize()
    await client.new_session(cwd=str(tmp_path))
    try:
        await client.prompt_text('Run the sample cell.')
        reply = ''.join(client.agent_messages())
        assert 'CELL-FINISHED-2C13' in reply
        assert first in reply and second in reply
        assert first_body not in reply
        assert reply.count(second_body) == 1

        starts = client.updates_of_type(ToolCallStart)
        completed = {
            update.tool_call_id: update for update in client.updates_of_type(ToolCallProgress)
            if update.status == 'completed'
        }
        fenced = f'````python\n{code}\n````'
        cell, = [start for start in starts if start.raw_input == {'code': code}]
        assert 'catalog' in cell.title
        assert '\n' not in cell.title
        source, = cell.content
        assert source.content.text == fenced
        completed_source, output = completed[cell.tool_call_id].content
        assert completed_source == source
        assert output.content.text == f'````text\n{reply}\n````'
        assert "# CELL-FINISHED-2C13 **literal** ```" in reply

        listing, *loads = [start for start in starts if start.kind == 'read']
        assert listing.raw_input == {}
        assert listing.title and '{}' not in listing.title
        assert '{}' not in completed[listing.tool_call_id].title
        assert [start.raw_input['skill_ids'] for start in loads] == [[first], [first, second, second], [second]]
        outcomes = [(first, None), (second, first), (None, second)]
        for start, (loaded, already_loaded) in zip(loads, outcomes, strict=True):
            requested, new, existing = [block.content.text for block in completed[start.tool_call_id].content]
            assert requested == start.content[0].content.text
            for key in start.raw_input['skill_ids']:
                assert key in start.title
                assert key in completed[start.tool_call_id].title
                assert key in requested
            for key in (first, second):
                assert (key in new) == (key == loaded)
                assert (key in existing) == (key == already_loaded)
    finally:
        await client.close_session()
