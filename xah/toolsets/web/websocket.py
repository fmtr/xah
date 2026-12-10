from functools import cached_property
from shutil import which
from typing import Annotated, ClassVar

from pydantic import Field
from pydantic.networks import AnyUrl, UrlConstraints
from pydantic_ai import ToolFailed

from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.terminal.base import TerminalOutput, TerminalTool
from xah.toolsets.terminal.terminal import Terminal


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
        raise NotImplementedError

    @property
    def handshake_headers(self) -> dict[str, str]:
        return {}

    @cached_property
    def expression(self) -> Expression:
        headers = [--arg.header == f"{name}: {value}" for name, value in self.handshake_headers.items()]
        return ex.websocat(
            --arg.text,
            --arg.linemode_strip_newlines,
            *headers,
            --arg,
            self.connection_url,
        )

    async def run(self) -> TerminalOutput:
        if which("websocat") is None:
            raise ToolFailed("WebSocket tools require websocat on PATH.")
        return await super().run()


class Input(InputBase):
    url: Annotated[AnyUrl, UrlConstraints(allowed_schemes=["ws", "wss"], host_required=True)] = Field(
        description="Outbound ws:// or wss:// URL.",
    )
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="Optional HTTP handshake headers. Values can appear in subprocess arguments and terminal output.",
    )

    @property
    def title(self) -> str:
        target = self.preview(str(self.url), limit=80)
        return f"Starting WebSocket client for {self.inline_code(target)}"

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(f"WebSocket endpoint: {self.inline_code(str(self.url))}")]


class WebSocket(Input, WebSocketOpenBase):
    """

    Start an outbound WebSocket client as a managed terminal. A running process
    does not confirm handshake success.

    """

    @property
    def connection_url(self) -> str:
        return str(self.url)

    @property
    def handshake_headers(self) -> dict[str, str]:
        return self.headers
