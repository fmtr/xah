import asyncio
from types import SimpleNamespace

import pytest
from corio import Path
from fastmcp import FastMCP
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.models.test import TestModel

from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.utils.toolset import Utils


class Cells:
    def __init__(self, toolsets: list[type[ToolsetBase]]) -> None:
        self.deps = HarnessAgentDeps(
            settings=SimpleNamespace(is_stacktrace_private_default=False),
            cwd_default=Path.cwd(),
            toolsets_classes=toolsets,
        )
        self.repl = self.deps.toolsets.repl

    async def call(self, code: str, call_id: str) -> str:
        ctx = RunContext(deps=self.deps, model=TestModel(), usage=RunUsage(), tool_call_id=call_id)
        execute = (await self.repl.get_tools(ctx))["execute"]
        return await self.repl.call_tool("execute", {"code": code}, ctx, execute)


@pytest.mark.asyncio
async def test_local_time_proceeds_while_remote_discovery_waits():
    server = FastMCP("synthetic-slow")
    discovery_started = asyncio.Event()
    release_discovery = asyncio.Event()

    @server.tool
    def status() -> str:
        return "remote-ready"

    class Slow(ToolsetMCP):
        URL = server

        async def list_tools(self):
            discovery_started.set()
            await release_discovery.wait()
            return await super().list_tools()

    cells = Cells([Utils, Slow])
    try:
        async with asyncio.timeout(10):
            local = (
                "assert 'slow' in tool.list()\n"
                "assert tool.utils.time().now is not None\n"
                "print('local-ready')"
            )
            assert await cells.call(local, "first-local") == "local-ready"
            assert not discovery_started.is_set()

            async with asyncio.TaskGroup() as group:
                remote = group.create_task(cells.call("print(tool.slow.status())", "remote"))
                await discovery_started.wait()
                assert await cells.call(local, "second-local") == "local-ready"
                assert not remote.done()
                release_discovery.set()
            assert remote.result() == "remote-ready"
    finally:
        await cells.repl.close_session()


@pytest.mark.asyncio
async def test_unavailable_server_does_not_block_catalog_or_other_servers():
    attempts = []
    server = FastMCP("synthetic-ready")

    @server.tool
    def status() -> str:
        return "remote-ready"

    class Ready(ToolsetMCP):
        URL = server

    class Unavailable(ToolsetMCP):
        URL = "https://unavailable.invalid/mcp"

        async def list_tools(self):
            attempts.append(self.name)
            raise OSError("Synthetic connection failure")

    cells = Cells([Unavailable, Ready, Utils])
    try:
        assert await cells.call("'unavailable' in tool.list()", "list") == "True"
        assert "ready.status" in await cells.call("tool.ready.info()", "ready-info")
        assert not attempts
        output = await cells.call("print(tool.unavailable.info())\nprint(tool.ready.status())", "both")
        assert "no tools discovered" in output
        assert "remote-ready" in output
        assert attempts == ["Unavailable"]
        assert await cells.call("tool.utils.time().now is not None", "local") == "True"
        assert attempts == ["Unavailable"]
    finally:
        await cells.repl.close_session()
