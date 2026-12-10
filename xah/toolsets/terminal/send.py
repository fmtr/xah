from pydantic import Field

from corio import strings
from corio.function import ccp, cp
from corio.hash import get_hash_readable
from xah.class_collections import classes
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import ValidationAbort
from xah.toolsets.terminal.base import ExistingTerminal, TerminalManagementTool, TerminalOutput
from xah.toolsets.terminal.terminal import TerminalInput, TerminalStatus


class SendOutput(TerminalOutput):
    input_id: str = Field(description="Identifier for the input sent to the terminal.")

    @property
    def agent(self) -> str:
        return strings.trim(self.receipt, self.message)

    @property
    def receipt(self) -> str:
        return f"Sent input with ID {self.input_id} to terminal {self.terminal.id}."


class Input(InputBase):
    terminal_id: str = Field(description="Identifier of the running terminal.")
    text: str = Field(description="Text to send to the terminal's standard input.")
    newline: bool = Field(
        default=True,
        description=strings.trim("""
            Append a line feed when true to submit the command. When false, send the text
            without a line ending so it remains pending for more input.
        """),
    )

    @property
    def title(self) -> str:
        preview = self.preview(self.text, limit=20)
        return f"Sending input `{preview}` to terminal `{self.terminal_id}`"

    @property
    def content(self):
        text = self.text
        if self.newline and not text.endswith("\n"):
            text += "\n"
        return [self.content_block(self.code_block(text, language="text"))]


class SendBase(TerminalManagementTool):
    """

    Write input to a managed terminal and log it with a call ID.

    """

    @property
    def wire_text(self) -> str:
        raise NotImplementedError

    @property
    def append_newline(self) -> bool:
        return True

    @classes
    def Validators(cls):
        return [RunningTerminal]

    @ccp
    def Output(cls) -> type[SendOutput]:
        return SendOutput

    @cp
    def input_id(self) -> str:
        return get_hash_readable(self.call_id, length=4)

    @cp
    def output(self) -> SendOutput:
        return self.Output(
            terminal=self.terminal,
            cwd_default=self.ctx.deps.cwd_default,
            input_id=self.input_id,
        )

    def log_text(self, wire_text: str) -> str:
        return wire_text

    async def run(self) -> SendOutput:
        package_name = self.ctx.deps.settings.paths.name.upper()
        text = self.wire_text
        log_text = self.log_text(text)
        terminal_input = TerminalInput(
            raw=text,
            log=f"\n[{package_name} INPUT {self.input_id}] {log_text}\n",
            newline=self.append_newline,
        )
        await self.terminal.send(terminal_input)
        return self.output


class Send(Input, SendBase):
    """

    Send text to a running managed terminal's standard input.

    """

    @property
    def wire_text(self) -> str:
        return self.text

    @property
    def append_newline(self) -> bool:
        return self.newline


class RunningTerminal(ExistingTerminal):
    async def validate(self):
        await super().validate()
        if self.terminal.status != TerminalStatus.RUNNING:
            raise ValidationAbort("Input can only be sent to a running terminal.")
