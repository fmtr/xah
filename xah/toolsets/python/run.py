from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

from pydantic import Field

from corio import strings
from corio.function import ccp
from corio.shell import ex
from corio.shell.dsl.expression import Expression
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool, ValidationAbort
from xah.toolsets.python.project import ProjectInput, PythonProjectTool
from xah.toolsets.terminal.base import TerminalOutput

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class PythonRunOutput(TerminalOutput):
    """

    Projection of the terminal running Python.

    """

    pass


class Input(ProjectInput):
    """

    Arguments passed to the Python interpreter.

    """

    args: list[str] = Field(description="Arguments to pass to Python as plain tokens.")

    @property
    def title(self) -> str:
        """

        Projected title previewing the interpreter arguments.

        """
        if not self.args:
            return "Running Python"
        args = self.preview(strings.join(self.args, sep=" "), limit=20)
        return f"Running Python `{args}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Show the Python command that will run.

        """
        command = strings.join(("python", *self.args))
        return [self.content_block(self.code_block(command, language="bash"))]


class Run(PythonProjectTool, Input):
    """

    Run Python in the selected project, with script paths relative to its root.

    """

    @ccp
    def Output(cls) -> type[PythonRunOutput]:
        """

        Output model projecting the run terminal.

        """
        return PythonRunOutput

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Project virtualenv and argument-shape validators.

        """
        return [*super().Validators, ValidArguments]

    @cached_property
    def expression(self) -> Expression:
        """

        Shell expression invoking the project interpreter.

        """
        return ex.python(*self.args)


class ValidArguments(Run):
    """

    Validator rejecting argument lists the Python tool cannot run.

    """

    async def validate(self) -> None:
        """

        Reject empty, self-invoking, or -c argument lists.

        """
        if not self.args:
            raise ValidationAbort("No arguments provided.")

        if self.args[0].lower() in {"python", "python3"}:
            raise ValidationAbort(
                "Do not include Python itself. Pass only arguments to Python."
            )

        if "-c" in self.args:
            from xah.toolsets.python.repl import REPL

            repl_name = self.toolset.get_name(REPL)
            message = f"Start a session with {repl_name} and send code through the terminal tools, or run a .py file."
            raise ValidationAbort(message)

