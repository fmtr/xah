from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic_ai import RunContext
from pydantic_ai.messages import InstructionPart

from corio import Path, strings
from corio.function import cp
from corio.iterator import ilist
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset

from xah.toolsets.terminal.terminal import Terminal

if TYPE_CHECKING:
    from xah.settings import Settings


class Terminals(Toolset):
    """

    Start and manage background shell commands.

    """

    def __init__(self, settings: Settings, cwd: Path, activated: bool = True) -> None:
        self.shell = settings.shell
        super().__init__(settings=settings, cwd=cwd, activated=activated)

    async def get_instructions(self, ctx: RunContext) -> list[InstructionPart]:
        from xah.toolsets.base.threshold import Threshold
        from xah.toolsets.fs.toolset import Files
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.terminal.send import Send
        from xah.toolsets.utils.toolset import Utils

        text = strings.trim(f"""
            # {self.name}

            Use `{self.get_name(Status)}` without a terminal ID to list current statuses.

            Completed output up to {Threshold.TERMINAL_INLINE_CHARS} characters is shown in full.
            Larger output and background terminal runs use a log file and show a short tail.
            Use the relevant tools to inspect output or manage a running process.


            - `{Files.name}` tools monitor output tails, search output, and inspect log files.
            - `{self.get_name(Send)}` to interact with a running terminal.
            - `{Utils.name}` tools to wait for output. Do not spam the `{self.get_name(Status)}` tool repeatedly.
        """)
        return [InstructionPart(content=text)]

    @cp
    def terminals(self) -> ilist[Terminal]:
        return ilist()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.terminal.kill import Kill
        from xah.toolsets.terminal.send import Send

        return [Status, Kill, Send]
