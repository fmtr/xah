from pydantic_ai import RunContext
from pydantic_ai.messages import InstructionPart

from corio import strings
from corio.function import cp
from corio.iterator import ilist
from xah.class_collections import classes
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class Management(Toolset):
    """

    Toolset management toolset.

    """

    IS_MANAGEMENT = True

    @cp
    def toolsets(self) -> ilist[type[ToolsetBase]]:
        return ilist()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        from xah.toolsets.management.activate import Activate

        return [Activate]

    async def get_instructions(self, ctx: RunContext) -> list[InstructionPart]:
        from xah.toolsets.management.activate import Activate

        activate = self.get_name(Activate)
        guidance = f"""
            ## Available Toolsets

            Use tools already present in your tool definitions directly. If a needed tool
            is missing, call `{activate}` with its toolset ID. Activation lasts for the
            session; do not activate the same toolset again.
        """
        details = [
            toolset.info.instruction
            for toolset in ctx.deps.toolsets.permitted
            if not toolset.IS_MANAGEMENT
        ]
        return [InstructionPart(content=strings.trim(guidance, *details))]
