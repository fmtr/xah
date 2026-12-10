import asyncio
from shutil import which
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from pydantic_ai import ToolFailed
from websockets.asyncio.server import serve

from corio import Path
from corio.iterator import ilist
from corio.shell import ex
from xah.toolsets.base.tool import ValidationAbort
from xah.toolsets.terminal.base import TerminalOutput
from xah.toolsets.terminal.kill import Kill
from xah.toolsets.terminal.send import Send
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.terminal import Terminal, TerminalStatus
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.toolset import Web
from xah.toolsets.web.websocket import WebSocket, WebSocketOpenBase, WebSocketTerminal
from xah.toolsets.web.websocket_send import (
    RunningWebSocket,
    WebSocketSend,
    WebSocketSendBase,
    WebSocketSendOutput,
)


@pytest.fixture
def ctx(tmp_path):
    terminal_store = SimpleNamespace(terminals=ilist())
    deps = SimpleNamespace(
        cwd_default=Path(tmp_path),
        terminals_dir=Path(tmp_path),
        settings=SimpleNamespace(paths=SimpleNamespace(name="sample")),
        toolsets=SimpleNamespace(all=SimpleNamespace(cls={Terminals: terminal_store})),
    )
    return SimpleNamespace(deps=deps, tool_call_id="sample-call")


@pytest.mark.asyncio
async def test_websocket_instructions_resolve_registered_tool_names(ctx):
    class CustomWeb(Web):
        ID = "CustomWeb"

    toolset = CustomWeb()
    instructions = await toolset.get_instructions(ctx)
    for owner, tools in ((toolset, (WebSocket, WebSocketSend)), (Terminals, (Status, Kill, Send))):
        for tool in tools:
            assert f"`{owner.get_name(tool)}`" in instructions[0].content


def test_websocket_open_args_and_projection(ctx):
    url = "wss://example.test/feed?q=a&other=b"
    args = {"url": url, "headers": {"X-Trace": "two words", "Origin": "https://example.test"}}
    tool = WebSocket.model_construct(**WebSocket.input.model_validate(args).model_dump())

    assert tool.timeout is None
    assert tool.expression.tokens() == [
        "websocat", "--text", "--linemode-strip-newlines",
        "--header=X-Trace: two words", "--header=Origin: https://example.test", "--", url,
    ]
    projection = Web.project_start(Web.get_name(WebSocket), raw_input=args)
    assert url in projection.content[0].content.text

    terminal = WebSocketTerminal(
        id="open-projection",
        expression=tool.expression,
        cwd=str(ctx.deps.cwd_default),
        output_path=ctx.deps.terminals_dir / "open.log",
    )
    terminal.output_path.touch()
    output = TerminalOutput(terminal=terminal, cwd_default=ctx.deps.cwd_default)
    projection = Web.project_progress(
        Web.get_name(WebSocket),
        raw_input=args,
        raw_output=output,
        serialized_output=output.agent,
        status="completed",
    )
    assert terminal.id in projection.content[0].content.text
    assert projection.locations[0].path == str(terminal.output_path)

    with pytest.raises(ValidationError):
        WebSocket.input.model_validate({"url": "https://example.test/feed"})


@pytest.mark.asyncio
async def test_missing_websocat_reports_dependency_without_registering_terminal(ctx, monkeypatch):
    monkeypatch.setattr("xah.toolsets.web.websocket.which", lambda name: None)
    tool = WebSocket.model_construct(ctx=ctx, url="ws://example.test/feed")
    with pytest.raises(ToolFailed, match="websocat"):
        await tool.run()
    assert not tool.terminals


@pytest.mark.parametrize(
    ("message", "wire_text", "language"),
    [
        ('  {"event": 1}  ', '  {"event": 1}  ', "text"),
        ({"event": "first\nsecond"}, '{"event":"first\\nsecond"}', "json"),
        (["alpha", None, False], '["alpha",null,false]', "json"),
    ],
)
def test_send_wire_text_and_input_projection(message, wire_text, language):
    args = {"terminal_id": "test-id", "message": message}
    tool = WebSocketSend.model_construct(**args)
    assert tool.wire_text == wire_text
    projection = Web.project_start(Web.get_name(WebSocketSend), raw_input=args)
    assert args["terminal_id"] in projection.title
    assert projection.content[0].content.text.startswith(f"```{language}\n")


@pytest.mark.asyncio
async def test_send_rejects_an_ordinary_terminal(ctx):
    terminal = Terminal(
        id="regular",
        expression=ex.cat(),
        cwd=str(ctx.deps.cwd_default),
        output_path=ctx.deps.terminals_dir / "ordinary.log",
        status=TerminalStatus.RUNNING,
    )
    validator = RunningWebSocket.model_construct(ctx=ctx, terminal_id=terminal.id)
    validator.terminals.append(terminal)
    with pytest.raises(ValidationAbort):
        await validator.validate()
    assert not terminal.output_path.exists()


def test_service_specializations_supply_url_and_payload():
    class ServiceOpen(WebSocketOpenBase):
        @property
        def connection_url(self) -> str:
            return "ws://example.test/events"

    class ServiceSend(WebSocketSendBase):
        method: str

        @property
        def payload(self):
            return {"jsonrpc": "2.0", "method": self.method}

    assert ServiceOpen.model_construct().expression.tokens()[-1] == "ws://example.test/events"
    assert ServiceSend.model_construct(method="sample").wire_text == '{"jsonrpc":"2.0","method":"sample"}'
    assert "message" not in ServiceSend.model_json_schema()["properties"]


@pytest.mark.asyncio
async def test_send_output_projection(ctx):
    terminal = WebSocketTerminal(
        id="projection-test",
        expression=ex.cat(),
        cwd=str(ctx.deps.cwd_default),
        output_path=ctx.deps.terminals_dir / "test.log",
    )
    args = {"terminal_id": terminal.id, "message": {"sample": True}}
    sender = WebSocketSend.model_construct(ctx=ctx, **args)
    sender.terminals.append(terminal)
    await terminal.start()
    try:
        await asyncio.sleep(0.05)
        output = await sender.run()
        assert isinstance(output, WebSocketSendOutput)
        assert '{"sample":true}' in terminal.output_path.read_text()
        projection = Web.project_progress(
            Web.get_name(WebSocketSend),
            raw_input={"terminal_id": terminal.id, "message": "sample"},
            raw_output=output,
            serialized_output=output.agent,
            status="completed",
        )
        assert terminal.id in projection.title
        assert output.input_id in projection.content[0].content.text
        assert projection.locations[0].path == str(terminal.output_path)
    finally:
        await terminal.kill()


@pytest.mark.skipif(which("websocat") is None, reason="requires websocat on PATH")
@pytest.mark.asyncio
async def test_websocket_round_trip_uses_terminal_transport(ctx, monkeypatch):
    received = asyncio.get_running_loop().create_future()

    async def handler(socket):
        message = await socket.recv()
        received.set_result((socket.request.headers["X-Sample"], message))
        await socket.send("sample-reply")

    monkeypatch.setattr(WebSocket, "QUICK_COMPLETION_TIMEOUT", 0.2)
    monkeypatch.setattr(WebSocket, "activate_async_tools", lambda self: None)
    monkeypatch.setattr(WebSocket, "notify", lambda self: None)
    monkeypatch.setattr(WebSocket, "cwd", ctx.deps.cwd_default)
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        tool = WebSocket.model_construct(
            ctx=ctx, url=f"ws://127.0.0.1:{port}/", headers={"X-Sample": "test value"},
        )
        opened = await tool.run()
        terminal = opened.terminal
        try:
            assert isinstance(terminal, WebSocketTerminal)
            sender = WebSocketSend.model_construct(ctx=ctx, terminal_id=terminal.id, message={"text": "a\nb"})
            validator = RunningWebSocket.model_construct(ctx=ctx, terminal_id=terminal.id)
            await validator.validate()
            await sender.run()
            assert await asyncio.wait_for(received, timeout=3) == ("test value", '{"text":"a\\nb"}')
            async with asyncio.timeout(3):
                while "sample-reply" not in terminal.output_path.read_text():
                    await asyncio.sleep(0.01)
        finally:
            await terminal.kill()
