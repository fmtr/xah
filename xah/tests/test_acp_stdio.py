import asyncio
import sys

import pytest
from corio import Path
from pydantic_ai import RunContext, RunUsage

from xah.harness.deps import HarnessAgentDeps
from xah.harness.controller.external import ExternalController
from xah.harness.controller.status import Status
from xah.options.path import PathRead, PathWrite
from xah.toolsets.subagent.approve import Approve
from xah.toolsets.subagent.close import Close
from xah.toolsets.subagent.inspect import Inspect
from xah.toolsets.subagent.result import Result
from xah.toolsets.subagent.send import Send
from xah.toolsets.subagent.toolset import Subagent
from xah.toolsets.utils.toolset import Utils


@pytest.mark.asyncio
async def test_command_discovery(tmp_path):
    from acp.schema import AvailableCommandsUpdate

    deps = HarnessAgentDeps(cwd_default=Path(tmp_path), toolsets_classes=[Subagent])
    registry = deps.toolsets.all.cls[Subagent]
    ctx = RunContext(deps=deps, model=None, usage=RunUsage())
    agent = ExternalController()
    agent.id = 'demo'
    agent.transcript = None
    registry.agents.append(agent)
    inspect = Inspect(ctx=ctx, toolset=registry, id=agent.id, view='commands')
    assert not (await inspect.run()).items
    commands = [dict(name=f'lookup{i}', description='Find a record', input=dict(hint='key')) for i in range(11)]
    for advertised in (commands, []):
        update = AvailableCommandsUpdate(session_update='available_commands_update', available_commands=advertised)
        await agent.session_update(agent.id, update)
        page = await inspect.run()
        assert page.total == len(advertised)
        assert page.items == advertised[:10]
        inspect.cursor = page.cursor
        assert (await inspect.run()).items == advertised[10:]
        inspect.cursor = 0


def test_message_boundaries():
    agent = ExternalController()
    agent.transcript = None
    agent.chunks = []
    agent.message_id = None
    for key, text in [('a', 'Look'), ('a', 'ing.'), ('b', 'Do'), ('b', 'ne.')]:
        agent.record('agent_message_chunk', dict(message_id=key, content=dict(type='text', text=text)))
    assert agent.output == 'Looking.\n\nDone.'


@pytest.mark.asyncio
async def test_stdio_session(tmp_path, caplog):
    workspace = Path(tmp_path)
    deps = HarnessAgentDeps(cwd_default=workspace, toolsets_classes=[Subagent, Utils])
    registry = deps.toolsets.all.cls[Subagent]
    notices = deps.feedback
    ctx = RunContext(deps=deps, model=None, usage=RunUsage())
    command = [sys.executable, '-m', 'xah.tests.audition_target', '--stdio']
    async with asyncio.timeout(30):
        agent = await ExternalController.start(command, workspace)
        registry.agents.append(agent)
        args = dict(ctx=ctx, toolset=registry, id=agent.id)
        first = await Send(**args, message='one').run()
        assert first.output == 'one'
        second = await Send(**args, message='two').run()
        assert second.output == 'one|two'
        assert not [record for record in caplog.records if record.exc_info and issubclass(record.exc_info[0], ValueError)]
        assert (await Result(**args, turn=1).run()).output == 'one'
        assert (await Inspect(**args).run()).total == 2
        (workspace / 'note.md').write_text('violet')
        paths = {PathRead.__name__: '.', PathWrite.__name__: '.'}
        await agent.configure(paths)
        current = {option.id: option.current_value for option in agent.config}
        assert paths.items() <= current.items()
        await agent.configure({'Files/Policy': 'approval'})
        for kind in ('reject_once', 'allow_once'):
            notices.clear()
            read = await Send(**args, message='read', wait=120).run()
            assert read.state == Status.RUNNING
            assert agent.id in notices[0].content
            pending = Inspect(**args, view='pending')
            request, = (await pending.run()).items
            assert 'note.md' in str(request['call'])
            option = next(item for item in request['options'] if item['kind'] == kind)
            await Approve(**args, request_id=request['request_id'], option_id=option['option_id']).run()
            assert not (await pending.run()).items
            await agent.worker
            assert (await Result(**args, turn=read.turns).run()).output == 'returned'
            exposed = any('violet' in str(event['data']) for event in agent.events)
            assert exposed == (kind == 'allow_once')
        immediate = agent.send('pause')
        await agent.cancel()
        assert immediate.status == Status.CANCELLED
        turn = agent.send('pause')
        while agent.output != 'started':
            await asyncio.sleep(0.01)
        await agent.cancel()
        assert turn.status == Status.CANCELLED
        assert turn.output is None
        assert agent.status == Status.READY
        await Close(**args).run()
        assert agent.status == Status.CLOSED
        assert agent.process.returncode is not None
        assert not registry.agents
