from pydantic import Field
from pydantic_ai import ToolFailed

from xah.class_collections import classes
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Tool, ValidationAbort
from xah.toolsets.ha.toolset import HomeAssistant as HomeAssistantToolset
from xah.toolsets.ha.websocket import HomeAssistantTerminal
from xah.toolsets.terminal.send import RunningTerminal, SendOutput
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.request import JsonValue
from xah.toolsets.web.websocket_send import WebSocketSendBase


class RunningHomeAssistant(RunningTerminal[HomeAssistantToolset]):
    """

    Validator rejecting a terminal not opened by the Home Assistant toolset.

    """

    async def validate(self) -> None:
        """

        Abort when the terminal is not a Home Assistant terminal.

        """
        await super().validate()
        if not isinstance(self.terminal, HomeAssistantTerminal):
            raise ValidationAbort("Select a terminal opened by the Home Assistant toolset.")


class Input(InputBase):
    """

    Home Assistant WebSocket terminal to authenticate.

    """

    terminal_id: str = Field(description="ID of the running Home Assistant WebSocket terminal.")

    @property
    def title(self) -> str:
        """

        Projected title naming the terminal to authenticate.

        """
        return f"Sending Home Assistant authentication to {self.inline_code(self.terminal_id)}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Explain the pending authentication message.

        """
        return [self.content_block("Send an authentication message using the configured access token.")]


class Authenticate(Input, WebSocketSendBase[HomeAssistantToolset]):
    """

    Send the configured Home Assistant token after the server sends auth_required.
    Sending the message does not confirm authentication. Check the terminal
    transcript for auth_ok or auth_invalid before sending commands with the
    generic WebSocket sender.

    """

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator requiring a Home Assistant terminal.

        """
        return [RunningHomeAssistant]

    async def run(self) -> SendOutput:
        """

        Send the token and point the agent at the status check.

        """
        output = await super().run()
        status_name = Terminals.get_name(Status)
        self.feedback(f"Use `{status_name}` to check for the server's authentication reply.")
        return output

    @property
    def payload(self) -> dict[str, JsonValue]:
        """

        Authentication message carrying the configured access token.

        """
        token = self.ctx.deps.settings.ha.token
        if not token:
            raise ToolFailed("Configure the Home Assistant access token before authenticating.")
        return {"type": "auth", "access_token": token.get_secret_value()}

    def log_text(self, wire_text: str) -> str:
        """

        Transcript line that omits the token.

        """
        return "Home Assistant authentication message (token omitted)"
