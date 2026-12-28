from pydantic import Field
from corio.function import ccp
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.terminal.base import TerminalManagementTool, TerminalOutput
from xah.toolsets.terminal.toolset import Terminals


class KillOutput(TerminalOutput):
    """

    Terminal state after the kill request.

    """

    pass


class Input(InputBase):
    """

    The terminal to stop.

    """

    terminal_id: str = Field(description="Identifier of the background terminal.")

    @property
    def title(self) -> str:
        """

        Projected title naming the terminal to stop.

        """
        return f"Stopping terminal `{self.terminal_id}`"


class Kill(Input, TerminalManagementTool[Terminals]):
    """

    Kill a background terminal process.

    """

    @ccp
    def Output(cls) -> type[KillOutput]:
        """

        Output class projecting the killed terminal.

        """
        return KillOutput

    async def run(self) -> TerminalOutput:
        """

        Kill the terminal and project its final state.

        """
        await self.terminal.kill()
        return self.output
