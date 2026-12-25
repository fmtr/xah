import asyncio
from shutil import which
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from websockets.asyncio.server import serve

from corio import Path, jsn
from corio.iterator import ilist
from corio.shell import ex
from xah.harness.deps import Feedback
from xah.toolsets.base.tool import ValidationAbort
from xah.toolsets.ha.authenticate import Authenticate, RunningHomeAssistant
from xah.toolsets.ha.settings import HomeAssistant as Settings
from xah.toolsets.ha.toolset import HomeAssistant
from xah.toolsets.ha.websocket import WebSocket
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.terminal import TerminalStatus
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.websocket import WebSocketTerminal


@pytest.fixture
def ctx(tmp_path):
    cwd = Path(tmp_path)
    terminals = ilist()
    deps = SimpleNamespace(
        cwd_default=cwd,
        terminals_dir=cwd,
        settings=SimpleNamespace(ha=Settings(token="synthetic-token"), paths=SimpleNamespace(name="sample")),
        toolsets=SimpleNamespace(all=SimpleNamespace(cls={Terminals: SimpleNamespace(terminals=terminals)})),
    )
    return SimpleNamespace(deps=deps, tool_call_id="test-call")


def test_home_assistant_websocket_uses_configured_endpoint(ctx):
    ctx.deps.settings.ha.url = "https://example.test/proxy/"
    opener = WebSocket.model_construct(ctx=ctx)
    assert opener.expression.tokens()[-1] == "wss://example.test/proxy/api/websocket"
    assert "url" not in WebSocket.model_json_schema()["properties"]


@pytest.mark.asyncio
async def test_authenticate_rejects_a_generic_websocket(ctx, monkeypatch):
    terminal = WebSocketTerminal(
        id="generic",
        expression=ex.cat(),
        cwd=str(ctx.deps.cwd_default),
        output_path=ctx.deps.terminals_dir / "generic.log",
        status=TerminalStatus.RUNNING,
    )
    send = AsyncMock()
    monkeypatch.setattr(WebSocketTerminal, "send", send)
    validator = RunningHomeAssistant.model_construct(ctx=ctx, terminal_id=terminal.id)
    validator.terminals.append(terminal)

    with pytest.raises(ValidationAbort):
        await validator.validate()

    send.assert_not_awaited()


@pytest.mark.skipif(which("websocat") is None, reason="requires websocat on PATH")
@pytest.mark.asyncio
async def test_home_assistant_auth_writes_token_to_socket_not_transcript(ctx, monkeypatch):
    token = ctx.deps.settings.ha.token.get_secret_value()
    feedback = Feedback()
    ctx.deps.feedback = feedback
    toolset = HomeAssistant()
    received = asyncio.get_running_loop().create_future()

    async def handler(socket):
        await socket.send('{"type":"auth_required"}')
        received.set_result(jsn.from_json(await socket.recv()))
        await socket.send('{"type":"auth_ok"}')

    monkeypatch.setattr(WebSocket, "cwd", ctx.deps.cwd_default)
    monkeypatch.setattr(WebSocket, "QUICK_COMPLETION_TIMEOUT", 0.2)
    monkeypatch.setattr(WebSocket, "activate_async_tools", lambda self: None)
    monkeypatch.setattr(WebSocket, "notify", lambda self: None)
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        ctx.deps.settings.ha.url = f"http://127.0.0.1:{port}"
        opener = WebSocket.model_construct(ctx=ctx, toolset=toolset)
        output = await opener.run()
        terminal = output.terminal
        try:
            async with asyncio.timeout(3):
                while "auth_required" not in terminal.output_path.read_text():
                    await asyncio.sleep(0.01)
            args = {"terminal_id": terminal.id}
            validator = RunningHomeAssistant.model_construct(ctx=ctx, **args)
            await validator.validate()
            auth = Authenticate.model_construct(ctx=ctx, toolset=toolset, **args)
            output = await auth.run()
            assert len(feedback) == 2
            assert toolset.get_name(Authenticate) in feedback[0].content
            assert Terminals.get_name(Status) in feedback[1].content
            assert await asyncio.wait_for(received, 3) == {"type": "auth", "access_token": token}

            tool_name = HomeAssistant.get_name(Authenticate)
            start = HomeAssistant.project_start(tool_name, raw_input=args)
            finish = HomeAssistant.project_progress(
                tool_name, raw_input=args, raw_output=output, serialized_output=output.agent, status="completed",
            )
            assert set(Authenticate.input.model_fields) == {"terminal_id", "request"}
            for text in (str(start), str(finish), output.agent, str(terminal.expression), terminal.output_path.read_text()):
                assert token not in text
        finally:
            await terminal.kill()
