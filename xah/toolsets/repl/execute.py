from typing import Any

from pydantic import Field

from xah.toolsets.base.output import Output, OutputString
from xah.toolsets.base.tool import Tool
from xah.toolsets.repl.dispatch import Dispatcher
from xah.toolsets.repl.toolset import Repl


class Execute(Tool[Repl]):
    """

    Run a Python cell in a persistent Monty REPL. Discover groups with tool.list(),
    read tool.<group>.info() for usage guidance, then tool.<group>.<name>.info()
    for arguments and result members.
    Calls are synchronous. Save results and display only what you need with print
    or a final expression. A declined call stops the cell and clears the REPL;
    earlier changes are not rolled back.

    """

    code: str = Field(
        description="Python source of the cell to run, retaining state from earlier cells.",
    )

    async def invoke(self, name: str, args: dict[str, Any]) -> Output | str:
        """

        Run one nested tool call and return a value the kernel can expose.

        """
        output = await Dispatcher(self).call(name, args)
        if isinstance(output, OutputString):
            return output.output

        return output

    async def run(self) -> str:
        await self.toolset.prepare(self.ctx)
        return await self.toolset.kernel.execute(self.code, self.invoke)
