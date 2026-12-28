from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from pydantic import Field

from corio import strings
from corio.function import ccp, cp
from corio.hash import get_hash_readable
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Tool, ValidationAbort
from xah.toolsets.terminal.base import ExistingTerminal, TerminalManagementTool, TerminalOutput
from xah.toolsets.terminal.terminal import TerminalInput, TerminalStatus
from xah.toolsets.terminal.toolset import Terminals

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class SendOutput(TerminalOutput):
    """

    Projection of a terminal after input was written to it.

    """

    input_id: Exposed[str] = Field(description="Identifier for the input sent to the terminal.")

    @property
    def receipt(self) -> Exposed[str]:
        """

        Confirmation that the input was written to the terminal.

        """
        return f"Sent input with ID {self.input_id} to terminal {self.terminal.id}."


class Input(InputBase):
    """

    Text to write to a running terminal, with an optional trailing newline.

    """

    terminal_id: str = Field(description="Identifier of the running terminal.")
    text: str = Field(description="Text to send to the terminal's standard input.")
    newline: bool = Field(
        default=True,
        description=strings.trim("""
            When true, append one line feed even if the text already ends in a newline.
            When false, send the text unchanged.
        """),
    )

    @property
    def title(self) -> str:
        """

        Projected title previewing the text and target terminal.

        """
        preview = self.preview(self.text, limit=20)
        return f"Sending input `{preview}` to terminal `{self.terminal_id}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The sent text as a code block, including the appended newline.

        """
        text = self.text
        if self.newline:
            text += "\n"
        return [self.content_block(self.code_block(text, language="text"))]


class SendBase(TerminalManagementTool):
    """

    Write input to a managed terminal and log it with a call ID.

    """

    @property
    def wire_text(self) -> str:
        """

        Exact text written to the terminal standard input.

        """
        raise NotImplementedError

    @property
    def append_newline(self) -> bool:
        """

        Whether a line feed is appended to the written text.

        """
        return True

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator requiring a running terminal.

        """
        return [RunningTerminal]

    @ccp
    def Output(cls) -> type[SendOutput]:
        """

        Output class projecting the terminal after the write.

        """
        return SendOutput

    @cp
    def input_id(self) -> str:
        """

        Short identifier derived from the call ID for this input.

        """
        return get_hash_readable(self.call_id, length=4)

    @cp
    def output(self) -> SendOutput:
        """

        Output pairing the terminal with the sent input identifier.

        """
        return self.Output(
            terminal=self.terminal,
            cwd_default=self.ctx.deps.cwd_default,
            input_id=self.input_id,
        )

    def log_text(self, wire_text: str) -> str:
        """

        Form of the input written into the terminal log.

        """
        return wire_text

    async def run(self) -> SendOutput:
        """

        Write the input, log it, then wait briefly for output activity.

        """
        package_name = self.ctx.deps.settings.paths.name.upper()
        text = self.wire_text
        log_text = self.log_text(text)
        terminal_input = TerminalInput(
            raw=text,
            log=f"\n[{package_name} INPUT {self.input_id}] {log_text}\n",
            newline=self.append_newline,
        )
        terminal = self.terminal
        sent_at = time.monotonic()
        await terminal.send(terminal_input)
        deadline = time.monotonic() + 2
        while not terminal.process.done():
            now = time.monotonic()
            idle = terminal.output_idle
            if now >= deadline or 0.1 <= idle < now - sent_at:
                break
            await asyncio.sleep(min(0.02, deadline - now))
        return self.output


class Send(Input, SendBase[Terminals]):
    """

    Send text to a running managed terminal's standard input.

    """

    @property
    def wire_text(self) -> str:
        """

        The requested text sent unchanged.

        """
        return self.text

    @property
    def append_newline(self) -> bool:
        """

        Newline handling requested by the caller.

        """
        return self.newline


class RunningTerminal(ExistingTerminal):
    """

    Validator rejecting a terminal that is not running.

    """

    async def validate(self) -> None:
        """

        Abort when the addressed terminal is not running.

        """
        await super().validate()
        if self.terminal.status != TerminalStatus.RUNNING:
            raise ValidationAbort("Input can only be sent to a running terminal.")
