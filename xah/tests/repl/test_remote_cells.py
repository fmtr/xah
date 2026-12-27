from keyword import iskeyword
from types import SimpleNamespace

import pytest
from corio import Path
from fastmcp import FastMCP
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.models.test import TestModel

from xah.harness.deps import HarnessAgentDeps
from xah.options.base import Policies, Policy
from xah.tests.repl.test_cell_approval import CellSession
from xah.toolsets.base.mcp import ToolsetMCP


@pytest.fixture
def remote():
    server = FastMCP('synthetic-remote')
    calls = []

    @server.tool(name='data-v2')
    def data(key: str) -> str:
        calls.append(key)
        return 'data-payload'

    @server.tool(name='import')
    def reserved(key: str) -> str:
        calls.append(key)
        return 'reserved-payload'

    @server.tool(name='info')
    def shadow(key: str) -> str:
        calls.append(key)
        return 'shadow-payload'

    class Remote(ToolsetMCP):
        URL = server

    return Remote, calls


class HeadlessCells:
    """

    Run cells through a session-less repl over the given toolsets.

    """

    def __init__(self, toolsets: list[type[ToolsetMCP]]):
        self.deps = HarnessAgentDeps(
            settings=SimpleNamespace(is_stacktrace_private_default=False),
            cwd_default=Path.cwd(),
            toolsets_classes=toolsets,
        )
        self.repl = self.deps.toolsets.repl

    async def start(self) -> None:
        ctx = RunContext(
            deps=self.deps, model=TestModel(), usage=RunUsage(),
            tool_call_id='outer', tool_call_approved=True,
        )
        self.ctx = ctx
        self.execute = (await self.repl.get_tools(ctx))['execute']

    async def cell(self, code: str) -> str:
        return await self.repl.call_tool('execute', {'code': code}, self.ctx, self.execute)


@pytest.mark.asyncio
async def test_remote_tools_are_callable_under_safe_names(remote):
    toolset, calls = remote
    cells = HeadlessCells([toolset])
    await cells.start()
    try:
        info = await cells.cell('print(tool.remote.info())')
        names = {line.split(':')[0] for line in info.splitlines() if line.startswith('remote.')}
        assert 'remote.data_v2' in names

        aliases = sorted(name for name in names if name != 'remote.data_v2')
        assert len(aliases) == 2
        suffixes = [name.split('.')[1] for name in aliases]
        assert all(suffix.isidentifier() and not iskeyword(suffix) for suffix in suffixes)

        payloads = [await cells.cell(f"print(tool.remote.{suffix}(key='k'))") for suffix in suffixes]
        assert sorted(payloads) == ['reserved-payload', 'shadow-payload']
        assert calls == ['k', 'k']
    finally:
        await cells.repl.close_session()


@pytest.mark.asyncio
async def test_remote_call_without_a_session_is_declined(remote):
    toolset, calls = remote
    cells = HeadlessCells([toolset])
    await cells.start()
    policy = cells.deps.toolsets.all.cls[toolset].options.cls[Policy]
    policy.current_value = Policies.APPROVAL
    try:
        reply = await cells.cell("saved = 1\ntool.remote.data_v2(key='alpha')\nprint('reached')")
        assert 'reached' not in reply
        assert calls == []
        assert 'NameError' in await cells.cell('print(saved)')
    finally:
        await cells.repl.close_session()


@pytest.mark.asyncio
async def test_remote_call_prompts_when_policy_is_approval(tmp_path, monkeypatch, remote):
    monkeypatch.setattr('sys.argv', ['workshop'])
    toolset, calls = remote
    session = CellSession(["tool.remote.data_v2(key='alpha')"], [toolset])
    await session.start(tmp_path)
    await session.client.set_config_option('Remote/Policy', 'approval')

    session.client.queue_permission_selected('allow_once')
    reply = await session.prompt('Read the remote value.')
    assert 'data-payload' in reply
    assert session.prompted() == [{'key': 'alpha'}]
    assert calls == ['alpha']


@pytest.mark.asyncio
async def test_declined_remote_call_stops_the_cell(tmp_path, monkeypatch, remote):
    monkeypatch.setattr('sys.argv', ['workshop'])
    toolset, calls = remote
    session = CellSession(["tool.remote.data_v2(key='alpha')\nprint('reached')"], [toolset])
    await session.start(tmp_path)
    await session.client.set_config_option('Remote/Policy', 'approval')

    session.client.queue_permission_selected('reject_once')
    reply = await session.prompt('Read the remote value.')
    assert 'reached' not in reply
    assert session.declined_inputs() == [{'key': 'alpha'}]
    assert calls == []
