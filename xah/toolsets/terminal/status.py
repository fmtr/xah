from pydantic import Field
from corio import Constants
from corio.function import ccp

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.terminal.base import TerminalManagementTool, TerminalOutput, TerminalStatuses
from xah.toolsets.terminal.toolset import Terminals


class StatusOutput(TerminalOutput):
    @property
    def title(self) -> str:
        command = self.preview(self.command, limit=20)
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} `{self.terminal.status}` `{command}`"


class Input(InputBase):
    terminal_id: str | None = Field(default=None, description="Identifier of the background terminal.")

    @property
    def title(self) -> str:
        if self.terminal_id is None:
            return "Listing terminal statuses"
        return f"Checking terminal `{self.terminal_id}`"


class Status(Input, TerminalManagementTool[Terminals]):
    """

    List terminal metadata or inspect one terminal. Logs are saved to disk, not displayed automatically.

    """

    @ccp
    def Output(cls) -> type[StatusOutput]:
        return StatusOutput

    KIND = Kinds.READ

    EVENT = "finished"

    async def run(self) -> StatusOutput | TerminalStatuses:
        if self.terminal_id is None:
            return TerminalStatuses(terminals=list(self.terminals))

        return self.output
