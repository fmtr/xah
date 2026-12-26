import asyncio
import sys

import pytest
from corio import Path
from pydantic_ai import ModelRetry, RunContext, RunUsage
from xah.toolsets.subagent.configure import Configure

from xah.class_collections import classes
from xah.harness.deps import HarnessAgentDeps
from xah.options.base import Policies, Policy
from xah.toolsets.management.toolset import Management
from xah.toolsets.utils.toolset import Utils
from xah.tests.test_acp_structured import CountingHarness
from corio.hash import get_hash_readable
from pydantic import ValidationError
from xah.toolsets.subagent.close import Close
from xah.toolsets.subagent.inspect import Inspect
from xah.toolsets.subagent.result import Result
from xah.toolsets.subagent.send import Send
from xah.toolsets.subagent.start import Start
from xah.toolsets.subagent.status import Status
from xah.toolsets.subagent.toolset import Subagent


def test_read_grant_validation(tmp_path):
    root = Path(tmp_path)
    (root / 'data').mkdir()
    deps = HarnessAgentDeps(cwd_default=root, toolsets_classes=[Subagent])
    deps.options.name['PathRead'].current_value = 'data'
    ctx = RunContext(deps=deps, model=None, usage=RunUsage())
    args = dict(ctx=ctx, toolset=deps.toolsets.all.name['Subagent'])
    assert Start(**args).read is None
    assert Start(**args, read='data').read == root / 'data'
    with pytest.raises(ValidationError):
        Start(**args, read='.')


def test_inherited_toolsets(tmp_path, monkeypatch):
    from xah.toolsets.todo.toolset import Todo

    class Parent(CountingHarness):
        @classes
        def Toolsets(cls):
            return [Management, Subagent, Utils, Todo]

    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])

    async def run():
        parent = await Parent.spawn(HarnessAgentDeps(cwd_default=Path(tmp_path)))
        deps = parent.harness.agent_source[0].deps
        registry = deps.toolsets.all.cls[Subagent]
        deps.toolsets.all.cls[Todo].options.cls[Policy].current_value = Policies.DISABLED
        deps.toolsets.all.cls[Utils].options.cls[Policy].current_value = Policies.APPROVAL
        ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='delegate')
        assert 'toolsets' not in Start.model_fields
        await Start(ctx=ctx, toolset=registry).run()
        child = registry.agents[0]
        tools = child.harness.agent_source[0].deps.toolsets
        assert [item.name for item in tools.permitted] == ['Management', 'Subagent', 'Utils']
        assert tools.agent == [tools.all.cls[Management]]
        assert tools.all.cls[Subagent] is not registry
        assert tools.all.cls[Utils].options.cls[Policy].value == Policies.APPROVAL
        args = dict(ctx=ctx, toolset=registry, id=child.id)
        change = Configure(**args, options={'Utils/Policy': 'disabled', 'Management/Policy': 'disabled'})
        result = await change.run()
        assert result.options == change.options
        config = await Inspect(**args, view='config').run()
        assert config.options['Utils/Policy'] == 'disabled'
        assert 'approval' in config.choices['Utils/Policy']
        assert 'full' not in config.choices['Utils/Policy']
        assert Utils not in tools.permitted.cls
        assert not tools.is_managed
        with pytest.raises(ModelRetry):
            await Configure(**args, options={'Utils/Policy': 'full'}).run()
        with pytest.raises(ModelRetry):
            await Configure(**args, options={'Todo/Policy': 'auto'}).run()
        await Configure(**args, options={'Utils/Policy': 'approval'}).run()
        assert Utils in tools.permitted.cls
        assert deps.toolsets.permitted == deps.toolsets.all[:3]
        await child.close()
        await parent.close()

    asyncio.run(run())


@pytest.mark.asyncio
@pytest.mark.parametrize('wait', [0, 60])
async def test_only_explicit_cancel_all_stops_descendants_and_reports_on_next_turn(tmp_path, monkeypatch, wait):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    started = asyncio.Event()
    requests = []

    class Parent(CountingHarness):
        @classes
        def Toolsets(cls):
            return [Subagent, Utils]

        @staticmethod
        async def respond(messages, info):
            requests.append(info.instructions or '')
            async for chunk in CountingHarness.respond(messages, info):
                yield chunk

    async def hold(output):
        started.set()
        await asyncio.Event().wait()

    root = await Parent.spawn(HarnessAgentDeps(cwd_default=Path(tmp_path)))
    deps = root.harness.agent_source[0].deps
    registry = deps.toolsets.all.cls[Subagent]
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='child')
    child = await Start(ctx=ctx, toolset=registry).start()
    nested = child.harness.agent_source[0].deps.toolsets.all.cls[Subagent]
    grandchild = await Parent.spawn(child.harness.agent_source[0].deps)
    nested.agents.append(grandchild)
    grandchild.process_result = hold
    grandchild.send('3')
    await asyncio.wait_for(started.wait(), 5)
    started.clear()
    child.process_result = hold
    send = Send(ctx=ctx, toolset=registry, id=child.id, message='4', wait=wait)
    pending = asyncio.create_task(send.run())
    await asyncio.wait_for(started.wait(), 5)
    if wait:
        pending.cancel()
    await asyncio.gather(pending, return_exceptions=True)
    await root.connection.cancel(session_id=root.session_id)
    for agent in (child, grandchild):
        assert not agent.worker.done()
    from pydantic_acp import SlashCommandRequest
    from xah.commands.base import CommandsProvider

    provider = CommandsProvider(agent_source=root.harness.agent_source, command_types=Parent.Commands)
    request = SlashCommandRequest(
        name='cancel', argument='all', raw_prompt='/cancel all',
        session=root.harness.agent_source[0].session, agent=root.harness.agent_source[0].agent,
    )
    await provider.handle_command(request)
    for agent in (child, grandchild):
        assert agent.turns[-1].status == 'cancelled'
        assert agent.status == 'ready'
    root.send('5')
    await root.worker
    assert child.id in requests[-1]
    assert registry.get_name(Send) in requests[-1]
    assert grandchild.id not in requests[-1]
    child.process_result = None
    child.send('6')
    await child.worker
    assert grandchild.id in requests[-1]
    root.send('7')
    await root.worker
    assert child.id not in requests[-1]
    await root.close()


def test_background_and_followup(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    class Parent(CountingHarness):
        @classes
        def Toolsets(cls):
            return [Subagent, Utils]
    notifications = []
    monkeypatch.setattr(Start, 'feedback', lambda self, message: notifications.append(message))
    deps = Parent(cwd_default=Path(tmp_path), settings=HarnessAgentDeps().settings, model=None).deps
    utils = deps.toolsets.all.cls[Utils]
    utils.activated = False
    ctx = RunContext(deps=deps, model=None, usage=RunUsage(), tool_call_id='sample-call')
    registry = deps.toolsets.all.name['Subagent']

    async def run():
        start = Start(ctx=ctx, toolset=registry, prompt='7', wait=0)
        response = await start.run()
        assert utils.activated
        key = response.id
        args = dict(ctx=ctx, toolset=registry, id=key)
        assert key == get_hash_readable(ctx.tool_call_id, length=4)
        agent = registry.agents.id[key]
        await agent.worker
        assert len(notifications) == 1
        assert key in notifications[0]
        reply = await Send(**args, message='5').run()
        assert reply.output == {'value': 12}
        assert (await Result(**args, turn=1).run()).output == {'value': 7}
        assert (await Inspect(**args).run()).total == 2
        config = await Inspect(**args, view='config').run()
        assert config.options['model'] == 'test:sum'
        assert config.choices['model'] == ['test:sum']
        change = dict(id=key, options={'Utils/Policy': 'disabled', 'model': 'test:sum'})
        configured = await Configure(ctx=ctx, toolset=registry, **change).run()
        updates = [event['data']['config_options'] for event in agent.events if event['kind'] == 'configured']
        assert len(updates) == 2
        assert next(item for item in updates[0] if item['id'] == 'Utils/Policy')['current_value'] != 'disabled'
        assert configured.options == change['options']
        for tool, inputs, output in [
            (Start, dict(prompt='7', wait=0), response),
            (Send, dict(id=key, message='5'), reply),
            (Configure, change, configured),
        ]:
            name = registry.get_name(tool)
            assert registry.project_start(name, raw_input=inputs).title
            projection = registry.project_progress(
                name, raw_input=inputs, raw_output=output,
                serialized_output=output.serialized_text, status='completed',
            )
            assert key in projection.title
            assert projection.status == 'completed'
            assert projection.content
        assert len(notifications) == 1
        await Close(**args).run()
        assert not (await Status(ctx=ctx, toolset=registry).run()).agents
        with pytest.raises(ModelRetry):
            await Result(**args).run()

    asyncio.run(run())
