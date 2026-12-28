from functools import cached_property
from shutil import which
from typing import Annotated, ClassVar

from pydantic import Field
from pydantic.networks import AnyUrl, UrlConstraints
from pydantic_ai import ToolFailed

from corio import strings
from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.terminal.base import TerminalOutput, TerminalTool
from xah.toolsets.terminal.kill import Kill
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.terminal import Terminal, TerminalStatus
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.toolset import Web


class WebSocketTerminal(Terminal):
    """

    A managed terminal running an outbound WebSocket client.

    """


class WebSocketOpenBase(TerminalTool):
    """

    Open a WebSocket terminal for a generic or service-specific endpoint.

    """

    TERMINAL_CLASS: ClassVar[type[Terminal]] = WebSocketTerminal
    timeout: int | None = Field(
        default=None,
        description="Optional subprocess lifetime cap in seconds. Leave unset unless the client should stop after a fixed time.",
    )

    @property
    def connection_url(self) -> str:
        """

        Endpoint the WebSocket client dials.

        """
        raise NotImplementedError

    @property
    def handshake_headers(self) -> dict[str, str]:
        """

        Extra headers sent during the opening handshake.

        """
        return {}

    @cached_property
    def expression(self) -> Expression:
        """

        Websocat command running the client in text line mode.

        """
        headers = [--arg.header == f"{name}: {value}" for name, value in self.handshake_headers.items()]
        return ex.websocat(
            --arg.text,
            --arg.linemode_strip_newlines,
            *headers,
            --arg,
            self.connection_url,
        )

    async def run(self) -> TerminalOutput:
        """

        Require websocat on PATH before opening the terminal.

        """
        if which("websocat") is None:
            raise ToolFailed("WebSocket tools require websocat on PATH.")
        return await super().run()


class Input(InputBase):
    """

    WebSocket endpoint to connect to and optional handshake headers.

    """

    url: Annotated[AnyUrl, UrlConstraints(allowed_schemes=["ws", "wss"], host_required=True)] = Field(
        description="Outbound ws:// or wss:// URL.",
    )
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="Optional HTTP handshake headers. Values can appear in subprocess arguments and terminal output.",
    )

    @property
    def title(self) -> str:
        """

        Projected title previewing the endpoint.

        """
        target = self.preview(str(self.url), limit=80)
        return f"Starting WebSocket client for {self.inline_code(target)}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The endpoint being dialled.

        """
        return [self.content_block(f"WebSocket endpoint: {self.inline_code(str(self.url))}")]


class WebSocket(Input, WebSocketOpenBase[Web]):
    """

    Start an outbound WebSocket client as a managed terminal. A running process
    does not confirm handshake success. Inspect incoming messages in the terminal
    transcript and stop the client with the terminal management tools.

    """

    async def run(self) -> TerminalOutput:
        """

        Open the client and explain how to drive the running terminal.

        """
        from xah.toolsets.web.websocket_send import WebSocketSend

        output = await super().run()
        if output.terminal.status == TerminalStatus.RUNNING:
            send_name = self.toolset.get_name(WebSocketSend)
            status_name = Terminals.get_name(Status)
            kill_name = Terminals.get_name(Kill)
            message = strings.trim(f"""
                Use `{send_name}` to send messages and `{status_name}` to inspect the transcript.
                Stop the client with `{kill_name}`.
            """)
            self.feedback(message)
        return output

    @property
    def connection_url(self) -> str:
        """

        The requested WebSocket URL.

        """
        return str(self.url)

    @property
    def handshake_headers(self) -> dict[str, str]:
        """

        Headers supplied by the caller.

        """
        return self.headers
