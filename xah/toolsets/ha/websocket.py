from typing import ClassVar
from urllib.parse import urlsplit, urlunsplit

from pydantic_ai import ToolFailed

from corio import strings
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.terminal.base import TerminalOutput
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.terminal import Terminal, TerminalStatus
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.ha.toolset import HomeAssistant as HomeAssistantToolset
from xah.toolsets.web.websocket import WebSocketOpenBase, WebSocketTerminal


class HomeAssistantTerminal(WebSocketTerminal):
    """

    Mark a terminal opened for the configured Home Assistant endpoint.

    """


class Input(InputBase):
    """

    Marker input for opening the configured Home Assistant WebSocket.

    """

    @property
    def title(self) -> str:
        """

        Projected title for the WebSocket open.

        """
        return "Opening the configured Home Assistant WebSocket"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Explain the pending WebSocket open.

        """
        return [self.content_block("Open the configured Home Assistant endpoint at `/api/websocket`.")]


class WebSocket(Input, WebSocketOpenBase[HomeAssistantToolset]):
    """

    Start a WebSocket terminal for the configured Home Assistant API.
    Wait for the server's auth_required message in the terminal transcript
    before sending authentication.

    """

    TERMINAL_CLASS: ClassVar[type[Terminal]] = HomeAssistantTerminal

    async def run(self) -> TerminalOutput:
        """

        Open the terminal and explain the authentication flow.

        """
        from xah.toolsets.ha.authenticate import Authenticate

        output = await super().run()
        if output.terminal.status == TerminalStatus.RUNNING:
            status_name = Terminals.get_name(Status)
            auth_name = self.toolset.get_name(Authenticate)
            message = strings.trim(f"""
                Check the transcript with `{status_name}`.
                Once the server sends `auth_required`, call `{auth_name}` on this session.
            """)
            self.feedback(message)
        return output

    @property
    def connection_url(self) -> str:
        """

        WebSocket URL derived from the configured HTTP URL.

        """
        url = self.ctx.deps.settings.ha.url
        if not url:
            raise ToolFailed("Configure the Home Assistant URL before opening a WebSocket.")
        parts = urlsplit(url)
        schemes = {"http": "ws", "https": "wss"}
        if parts.scheme not in schemes or not parts.hostname:
            raise ToolFailed("The configured Home Assistant URL must be an HTTP or HTTPS URL.")
        path = f"{parts.path.rstrip('/')}/api/websocket"
        return urlunsplit((schemes[parts.scheme], parts.netloc, path, "", ""))
