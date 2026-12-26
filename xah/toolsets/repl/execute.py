from typing import Any

from pydantic import Field

from xah.toolsets.base.output import Output, OutputString
from xah.toolsets.base.tool import Tool
from xah.toolsets.repl.dispatch import Dispatcher
from xah.toolsets.repl.toolset import Repl


class Execute(Tool[Repl]):
    """

    Run a Python cell in a persistent Monty REPL. Use tool.list() and tool.files.info()
    for discovery. Calls are synchronous. Print or end with an expression to display data.

    """

    EXTERNALIZE_OUTPUT = False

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
        return await self.toolset.kernel.execute(self.code, self.invoke)
