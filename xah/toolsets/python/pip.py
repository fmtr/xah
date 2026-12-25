from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from pydantic import Field

from corio import strings
from corio.function import ccp
from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.python.toolset import Python
from xah.toolsets.terminal.base import TerminalOutput, TerminalTool

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class PipOutput(TerminalOutput):
    pass


class Input(InputBase):
    args: list[str] = Field(description="Arguments to pass to pip as plain tokens without shell syntax.")

    @property
    def title(self) -> str:
        if not self.args:
            return "Running pip"
        args = self.preview(strings.join(self.args, sep=" "), limit=20)
        return f"Running pip `{args}`"

    @property
    def content(self) -> list[ProjectionContent]:
        command = strings.join(("python", "-m", "pip", *self.args))
        return [self.content_block(self.code_block(command, language="bash"))]


class Pip(TerminalTool[Python], Input):
    """

    Run pip through the current Python interpreter.

    """

    @ccp
    def Output(cls) -> type[PipOutput]:
        return PipOutput

    @cached_property
    def expression(self) -> Expression:
        return ex.python(-arg.m + "pip", *self.args)
