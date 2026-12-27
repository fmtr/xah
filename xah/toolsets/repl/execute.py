from typing import Any

from pydantic import Field

from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output, OutputString
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Tool
from xah.toolsets.repl.dispatch import Dispatcher
from xah.toolsets.repl.toolset import Repl


class Input(InputBase):
    code: str = Field(
        description="Python source of the cell to run, retaining state from earlier cells.",
    )

    @property
    def title(self) -> str:
        preview = self.preview(self.code, limit=20)
        return f'Execute Python cell {self.inline_code(preview)}'

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.code_block(self.code, language='python'))]


class ExecuteOutput(OutputString):
    @property
    def content(self) -> list[ProjectionContent]:
        if not self.output:
            return []
        return [self.content_block(self.code_block(self.output, language='text'))]


class Execute(Tool[Repl], Input):
    """

    Run a Python cell in a persistent Monty REPL. Discover groups with tool.list(),
    read tool.<group>.info() for usage guidance, then tool.<group>.<name>.info()
    for arguments and result members. For first use of a remote group, reference
    it directly as tool.<group> in the cell; listing groups does not contact it.
    Calls are synchronous. Save results and display only what you need with print
    or a final expression. A declined call stops the cell and clears the REPL;
    earlier changes are not rolled back.

    """

    async def run(self) -> str:
        catalog = await self.toolset.prepare(self.ctx, self.code)
        dispatcher = Dispatcher(self, catalog)

        async def invoke(name: str, args: dict[str, Any]) -> Output | str:
            output = await dispatcher.call(name, args)
            return output.output if isinstance(output, OutputString) else output

        return await self.toolset.kernel.execute(self.code, invoke, catalog=catalog)
