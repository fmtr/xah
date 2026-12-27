from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from corio import Path
from pydantic_ai import RunContext, RunUsage
from pydantic_ai.models.test import TestModel

from xah.harness.deps import HarnessAgentDeps
from xah.toolsets.base.mcp import ToolsetMCP
from xah.toolsets.gw.gmail import Gmail
from xah.toolsets.gw.settings import GoogleWorkspace
from xah.toolsets.utils.toolset import Utils


@pytest.mark.asyncio
async def test_signed_out_gmail_neither_connects_nor_starts_login(tmp_path, monkeypatch):
    connect = AsyncMock(side_effect=AssertionError("Unexpected Gmail connection"))
    monkeypatch.setattr(ToolsetMCP, "list_tools", connect)
    settings = SimpleNamespace(
        path=SimpleNamespace(home=Path(tmp_path)),
        paths=SimpleNamespace(name="synthetic-agent"),
        google_workspace=GoogleWorkspace(),
        is_stacktrace_private_default=False,
    )
    deps = HarnessAgentDeps(settings=settings, cwd_default=Path(tmp_path), toolsets_classes=[Gmail, Utils])
    repl = deps.toolsets.repl
    ctx = RunContext(deps=deps, model=TestModel(), usage=RunUsage(), tool_call_id="outer")
    execute = (await repl.get_tools(ctx))["execute"]
    try:
        local = "assert 'gmail' in tool.list()\nprint(tool.utils.time().now is not None)"
        assert await repl.call_tool("execute", {"code": local}, ctx, execute) == "True"
        reply = await repl.call_tool("execute", {"code": "tool.gmail.info()"}, ctx, execute)
        assert "sign-in" in reply
        connect.assert_not_awaited()
        assert not (tmp_path / "google_workspace" / "gmail" / "auth_url.txt").exists()
    finally:
        await repl.close_session()


@pytest.mark.asyncio
async def test_tool_oauth_refuses_interactive_redirect(monkeypatch, tmp_path):
    class Remote(ToolsetMCP):
        URL = "https://remote.invalid/mcp"
        CLIENT_OPTIONS = {"auth": "oauth"}

    monkeypatch.setattr("fastmcp.client.auth.oauth.webbrowser.open", pytest.fail)
    settings = SimpleNamespace(
        path=SimpleNamespace(home=Path(tmp_path)),
        paths=SimpleNamespace(name="synthetic-agent"),
        google_workspace=GoogleWorkspace(),
    )
    gmail = Gmail(settings=settings)
    links = []
    # Model an explicit sign-in running on its own client while tools use Gmail.
    gmail.Auth.client.transport.auth.show_url = links.append
    for owner in (Remote(), gmail):
        oauth = owner.client.transport.auth
        with pytest.raises(RuntimeError, match="Interactive MCP sign-in"):
            await oauth.redirect_handler("https://example.invalid/login")
    assert not links
    assert not (tmp_path / "google_workspace" / "gmail" / "auth_url.txt").exists()
