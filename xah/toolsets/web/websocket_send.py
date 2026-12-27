import json

from pydantic import Field

from corio import jsn
from corio.function import ccp
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Tool, ValidationAbort
from xah.toolsets.terminal.send import RunningTerminal, SendBase, SendOutput
from xah.toolsets.web.request import JsonValue
from xah.toolsets.web.toolset import Web
from xah.toolsets.web.websocket import WebSocketTerminal


class RunningWebSocket(RunningTerminal[Web]):
    async def validate(self) -> None:
        await super().validate()
        if not isinstance(self.terminal, WebSocketTerminal):
            raise ValidationAbort(f"Terminal '{self.terminal_id}' is not a WebSocket session.")


class WebSocketSendOutput(SendOutput):
    @property
    def receipt(self) -> Exposed[str]:
        """

        Confirmation that the message was written to the WebSocket client.

        """
        return f"Wrote input {self.input_id} to the WebSocket client in terminal {self.terminal.id}."

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.receipt), *super().content]


class WebSocketSendBase(SendBase):
    """

    Send text or structured data to an existing WebSocket terminal.

    """

    @property
    def payload(self) -> str | dict[str, JsonValue] | list[JsonValue]:
        raise NotImplementedError

    @property
    def wire_text(self) -> str:
        payload = self.payload
        if isinstance(payload, str):
            return payload
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

    @classes
    def Validators(cls) -> list[type[Tool]]:
        return [RunningWebSocket]

    @ccp
    def Output(cls) -> type[WebSocketSendOutput]:
        return WebSocketSendOutput


class Input(InputBase):
    terminal_id: str = Field(description="ID of the running WebSocket terminal.")
    message: str | dict[str, JsonValue] | list[JsonValue] = Field(
        description="Single-line plain text, or an object or array to serialize as JSON.",
    )

    @property
    def title(self) -> str:
        return f"Writing a WebSocket message to {self.inline_code(self.terminal_id)}"

    @property
    def content(self) -> list[ProjectionContent]:
        if isinstance(self.message, str):
            return [self.content_block(self.code_block(self.message, language="text"))]
        text = jsn.to_json(self.message)
        return [self.content_block(self.code_block(text, language="json"))]


class WebSocketSend(Input, WebSocketSendBase[Web]):
    """

    Write a message to a running WebSocket client, without waiting for peer
    acknowledgement. Websocat handles empty, multiline, or oversized text.
    If you also write directly to the terminal, leave stdin at a line boundary
    before using this tool.

    """

    @property
    def payload(self) -> str | dict[str, JsonValue] | list[JsonValue]:
        return self.message
