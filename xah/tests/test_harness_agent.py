from types import SimpleNamespace

import pytest
from corio import Path
from fastmcp import FastMCP
from pydantic_acp import compose_projection_maps
from pydantic_ai import RunContext, RunUsage
from corio import jsn
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.models.test import TestModel

from xah.caps.notifications import Notifications
from xah.class_collections import classes
from xah.harness.base import Harness, HarnessAcp, HarnessBase
from xah.harness.deps import HarnessAgentDeps, HarnessDeps
from xah.harness.manager import ToolsetsManagerAgent
from xah.options.base import Policies, Policy
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.fs.toolset import Files
from xah.toolsets.shell.toolset import Shell
from xah.toolsets.todo.toolset import Todo
from xah.toolsets.utils.toolset import Utils


def test_harness_base_is_directly_usable():
    agent = HarnessBase(model=TestModel(), cwd_default=Path.cwd(), settings=SimpleNamespace(is_stacktrace_private_default=False))
    assert isinstance(agent.deps, HarnessAgentDeps)
    assert agent.deps.toolsets.all == []
    assert isinstance(agent.agent_capabilities[0], Notifications)
    assert agent.agent_capabilities[1:] == [agent.stuck_loop_detection, agent.model_traffic_logger]
    assert issubclass(HarnessDeps, HarnessAgentDeps)
    assert Harness is not HarnessAcp


@pytest.fixture
def remote():
    server = FastMCP('synthetic-service')
    calls = []

    @server.tool
    def sample_signal(key: str) -> str:
        calls.append(key)
        return 'synthetic-payload'

    class Signal(ToolsetMCP):
        URL = server

    return Signal, calls


def test_mcp_toolset_noops_projection_lookups(remote):
    signal, _ = remote
    projection_map = compose_projection_maps([signal])
    assert signal.get_tool('remote_lookup', None) is None
    assert projection_map.project_start('remote_lookup', raw_input={}) is None
    assert projection_map.project_progress(
        'remote_lookup', raw_input={}, raw_output={}, serialized_output='{}', status='completed',
    ) is None


@pytest.mark.parametrize('deps_class', [HarnessAgentDeps, HarnessDeps])
@pytest.mark.asyncio
async def test_only_execute_is_registered(deps_class, remote):
    signal, _ = remote
    deps = deps_class(settings=SimpleNamespace(is_stacktrace_private_default=False), cwd_default=Path.cwd(), toolsets_classes=[Files, Shell, signal])
    manager = deps.toolsets
    assert isinstance(manager, ToolsetsManagerAgent)
    assert manager is deps.toolsets
    assert manager.all.cls[Files] is manager.for_tool('files.read')
    assert manager.all.cls[Shell] is manager.all.name['Shell']
    mcp = manager.mcp[0]
    assert mcp is manager.all.cls[signal]
    assert mcp.settings is deps.settings
    assert mcp.client is not signal().client
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage())
    combined = deps.get_toolset(ctx)
    assert set(await combined.get_tools(ctx)) == {'execute'}
    assert mcp not in combined.toolsets


@pytest.mark.asyncio
async def test_harness_discovers_and_runs_native_mcp_tool(remote):
    signal, calls = remote

    class SampleHarness(HarnessBase):
        @classes
        def Instructions(cls):
            return []

        @classes
        def Toolsets(cls):
            return [signal]

    async def respond(messages, info):
        assert [tool.name for tool in info.function_tools] == ['execute']
        if len(messages) == 1:
            code = "tool.signal.sample_signal(key='sample')"
            yield {0: DeltaToolCall('execute', jsn.to_json({'code': code}))}
        else:
            yield 'done'

    harness = SampleHarness(model=FunctionModel(stream_function=respond), cwd_default=Path.cwd(), settings=SimpleNamespace(is_stacktrace_private_default=False))
    manager = harness.deps.toolsets
    try:
        result = await harness.agent.run('Inspect the sample signal.', deps=harness.deps)
        returns = [part for msg in result.all_messages() for part in msg.parts if isinstance(part, ToolReturnPart)]
        assert [part.tool_name for part in returns] == ['execute']
        assert 'synthetic-payload' in returns[0].content
        assert calls == ['sample']
        assert not manager.mcp[0].is_running
    finally:
        await manager.repl.close_session()


@pytest.mark.asyncio
async def test_policy_change_updates_discovery_and_revokes_saved_reference(remote):
    signal, calls = remote
    deps = HarnessAgentDeps(settings=SimpleNamespace(is_stacktrace_private_default=False), cwd_default=Path.cwd(), toolsets_classes=[signal, Utils])
    repl = deps.toolsets.repl
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage(), tool_call_id='outer')
    execute = (await repl.get_tools(ctx))['execute']

    async def cell(code):
        return await repl.call_tool('execute', {'code': code}, ctx, execute)

    policy = deps.toolsets.all.cls[signal].options.cls[Policy]
    try:
        assert await cell("saved = tool.signal.sample_signal\nn = 14\n'signal' in tool.list()") == 'True'
        policy.current_value = Policies.DISABLED
        assert await cell("'signal' in tool.list()") == 'False'
        await cell("saved(key='blocked')")
        assert calls == []
        assert await cell('n * 3') == '42'
        policy.current_value = Policies.APPROVAL
        await cell("tool.signal.sample_signal(key='unapproved')")
        assert calls == []
        policy.current_value = Policies.FULL
        assert 'synthetic-payload' in await cell("tool.signal.sample_signal(key='allowed')")
        assert calls == ['allowed']
    finally:
        await repl.close_session()


@pytest.mark.asyncio
async def test_headless_cell_cannot_self_approve_patch(tmp_path):
    deps = HarnessAgentDeps(settings=SimpleNamespace(is_stacktrace_private_default=False), cwd_default=Path(tmp_path), toolsets_classes=[Files])
    files = deps.toolsets.all.cls[Files]
    policy = files.options.cls[Policy]
    policy.current_value = Policies.APPROVAL
    repl = deps.toolsets.repl
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage(), tool_call_id='outer', tool_call_approved=True)
    execute = (await repl.get_tools(ctx))['execute']
    patch = """--- /dev/null
+++ b/note.txt
@@ -0,0 +1 @@
+sample
"""
    args = {'code': f"tool.files.patch(patch={patch!r})"}
    try:
        await repl.call_tool('execute', args, ctx, execute)
        assert not (tmp_path / 'note.txt').exists()
        assert not files.instances
        policy.current_value = Policies.FULL
        await repl.call_tool('execute', args, ctx, execute)
        assert (tmp_path / 'note.txt').read_text() == 'sample\n'
    finally:
        await repl.close_session()


def test_acp_options_and_lookup_share_instances_even_when_disabled(remote):
    signal, _ = remote
    deps = HarnessDeps(settings=SimpleNamespace(is_stacktrace_private_default=False), cwd_default=Path.cwd(), toolsets_classes=[Todo, Shell, signal])
    manager = deps.toolsets
    assert manager.permitted == manager.all
    for owner in manager.all:
        policy = deps.options.name[f'{owner.name}/Policy']
        assert policy is owner.options.cls[Policy]
        policy.current_value = Policies.DISABLED
        assert owner not in manager.permitted
        assert owner is manager.all.name[owner.name]
    assert not manager.permitted
