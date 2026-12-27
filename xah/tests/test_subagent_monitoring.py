import asyncio

import pytest
from acp.schema import (
    AgentMessageChunk, ContentToolCallContent, PermissionOption, PromptResponse,
    TextContentBlock, ToolCallProgress, ToolCallStart, ToolCallUpdate,
)
from corio import Path
from pydantic_ai import ModelRetry, RunContext, RunUsage

from xah.harness.controller.base import Controller
from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.subagent.approve import Approve
from xah.toolsets.subagent.inspect import Inspect
from xah.toolsets.subagent.result import Result
from xah.toolsets.subagent.toolset import Subagent


class RecordedSession(Controller[str]):
    output = '{incomplete'

    async def prompt(self, message: str) -> PromptResponse:
        return PromptResponse(stop_reason='end_turn')

    async def cancel(self) -> None:
        pass

    async def disconnect(self) -> None:
        pass


@pytest.fixture
def session(tmp_path):
    deps = HarnessAgentDeps(cwd_default=Path(tmp_path), toolsets_classes=[Subagent])
    registry = deps.toolsets.all.cls[Subagent]
    agent = RecordedSession()
    agent.id = 'sample'
    registry.agents.append(agent)
    context = RunContext(deps=deps, model=None, usage=RunUsage())
    return agent, dict(ctx=context, toolset=registry, id=agent.id)


@pytest.mark.asyncio
async def test_event_tail_and_continuation_ignore_stream_noise_in_activity(session):
    agent, args = session
    empty = await Inspect(**args, view='events', tail=True).run()
    assert (empty.start, empty.cursor, empty.total) == (0, 0, 0)
    for index in range(32):
        await agent.session_update(agent.id, AgentMessageChunk(
            session_update='agent_message_chunk', message_id='reply',
            content=TextContentBlock(type='text', text=str(index)),
        ))
    tail = await Inspect(**args, view='events', tail=True).run()
    assert (tail.start, tail.cursor, tail.total) == (22, 32, 32)
    assert [item['data']['content']['text'] for item in tail.items] == [str(i) for i in range(22, 32)]
    update = ToolCallStart(session_update='tool_call', tool_call_id='read', title='Read report')
    await agent.session_update(agent.id, update)
    newer = await Inspect(**args, view='events', cursor=tail.cursor).run()
    assert (newer.start, newer.cursor, newer.total) == (32, 33, 33)
    assert newer.items[0]['data']['tool_call_id'] == 'read'
    activity = await Inspect(**args, view='activity').run()
    assert activity.total == 1
    assert activity.latest_action['first_event'] == 32
    assert activity.latest_failure is None
    with pytest.raises(ModelRetry):
        await Inspect(**args, view='events', tail=True, cursor=0).run()


@pytest.mark.asyncio
async def test_activity_pairs_interleaved_calls_and_preserves_large_raw_event(session):
    agent, args = session
    for key, command in [('check', 'uv run pytest unit'), ('read', 'cat report')]:
        await agent.session_update(agent.id, ToolCallStart(
            session_update='tool_call', tool_call_id=key, title=key, kind='execute',
            status='in_progress', raw_input={'command': command}, field_meta={'xah.dev/toolName': 'shell.run'},
        ))
    body = 'diagnostic:' + 'x' * 20_000
    await agent.session_update(agent.id, ToolCallProgress(
        session_update='tool_call_update', tool_call_id='check', status='failed', raw_output=body,
        content=[ContentToolCallContent(type='content', content=TextContentBlock(type='text', text=body))],
    ))
    await agent.session_update(agent.id, ToolCallProgress(
        session_update='tool_call_update', tool_call_id='check', title='Check finished',
    ))
    page = await Inspect(**args, view='activity').run()
    assert [item['call_id'] for item in page.items] == ['check', 'read']
    action = page.latest_action
    assert action == page.latest_failure == page.items[0]
    assert (action['first_event'], action['last_event']) == (0, 3)
    assert action['command'] == 'uv run pytest unit'
    assert (action['kind'], action['status'], action['title']) == ('execute', 'failed', 'Check finished')
    assert action['preview'].startswith('diagnostic:')
    assert len(action['preview']) <= 360
    filtered = await Inspect(**args, view='activity', activity_filter='failures', tool_name='shell.run', tail=True).run()
    assert filtered.items == [action]
    assert (filtered.start, filtered.cursor, filtered.total) == (0, 1, 1)
    unrelated = await Inspect(**args, view='activity', tool_name='python.test').run()
    assert unrelated.items == []
    assert unrelated.latest_action is unrelated.latest_failure is None
    assert action['preview_event'] == action['failure_event'] == 2
    raw = await Inspect(**args, view='events', cursor=action['preview_event'], limit=1).run()
    payload = raw.items[0]['data']
    assert raw.cursor == 3
    assert payload['content'][0]['content']['text'] == payload['raw_output'] == body


@pytest.mark.asyncio
async def test_process_failure_and_reused_call_id_are_separate_from_turn_completion(session):
    agent, args = session
    for code in (2, 0):
        agent.send('Read a reply')
        await agent.session_update(agent.id, ToolCallProgress(
            session_update='tool_call_update', tool_call_id='check', title='go test ./...',
            status='completed', field_meta={'xah.dev/exitCode': code, 'xah.dev/toolName': 'python.test'},
        ))
        await agent.worker
    page = await Inspect(**args, view='activity').run()
    assert [(row['turn'], row['exit_code'], row['failed']) for row in page.items] == [(1, 2, True), (2, 0, False)]
    assert page.latest_action['tool_name'] == 'python.test'
    assert page.latest_failure == page.items[0]
    history = await Inspect(**args, view='history').run()
    assert [row['status'] for row in history.items] == ['completed', 'completed']
    assert all('output' not in row for row in history.items)
    result = await Result(**args).run()
    assert (result.turn, result.output) == (2, '{incomplete')


@pytest.mark.asyncio
async def test_activity_cursor_stays_stable_when_older_calls_change(session):
    agent, args = session
    for key in ('suite', 'read'):
        await agent.session_update(agent.id, ToolCallStart(
            session_update='tool_call', tool_call_id=key, title=key, status='in_progress',
        ))
    tail = await Inspect(**args, view='activity', tail=True, limit=1).run()
    assert (tail.start, tail.cursor) == (1, 2)
    assert tail.items[0]['call_id'] == 'read'
    summary = """Terminal `job` running `pytest` for a second.
Last output: now.
Status: `completed`; exit code: `1`."""
    await agent.session_update(agent.id, ToolCallProgress(
        session_update='tool_call_update', tool_call_id='suite', title='Running Python test suite',
        status='completed', content=[
            ContentToolCallContent(type='content', content=TextContentBlock(type='text', text=summary)),
        ],
    ))
    page = await Inspect(**args, view='activity', cursor=tail.cursor).run()
    assert not page.items
    assert page.total == page.cursor == 2
    assert page.latest_action['call_id'] == 'suite'
    assert page.latest_action['tool_name'] is None
    assert page.latest_action['exit_code'] is None
    assert page.latest_failure is None
    assert tail.latest_action['call_id'] == 'read'


@pytest.mark.asyncio
async def test_permission_preview_and_decision_are_not_truncated(session):
    agent, args = session
    payload = 'x' * 1000
    call = ToolCallUpdate(tool_call_id='write', raw_input={'text': payload})
    reject = PermissionOption(option_id='no', kind='reject_once', name='Reject')
    requested = asyncio.Event()
    agent.on_permission = lambda _: requested.set()
    request = asyncio.create_task(agent.request_permission(agent.id, call, [reject]))
    async with asyncio.timeout(5):
        await requested.wait()
        pending = await Inspect(**args, view='pending').run()
        item, = pending.items
        assert item['call']['raw_input'] == {'text': payload}
        assert item['options'][0]['option_id'] == 'no'
        await Approve(**args, request_id=item['request_id'], option_id='no').run()
        answer = await request
    assert answer.outcome.option_id == 'no'
    assert not (await Inspect(**args, view='pending').run()).items
    activity = await Inspect(**args, view='activity').run()
    assert not activity.items
    raw = await Inspect(**args, view='events', tail=True).run()
    assert [event['kind'] for event in raw.items] == ['permission', 'response']
    assert raw.items[-1]['data'] == {'request': item['request_id'], 'choice': 'no'}
