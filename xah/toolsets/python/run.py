from functools import cached_property

from cached_classproperty import cached_classproperty
from pydantic import Field

from corio import strings
from corio.function import ccp
from corio.shell import ex
from xah.class_collections import classes
from xah.toolsets.base.tool import ValidationAbort
from xah.toolsets.python.project import ProjectInput, PythonProjectTool
from xah.toolsets.terminal.base import TerminalOutput


class PythonRunOutput(TerminalOutput):
    pass


class Input(ProjectInput):
    args: list[str] = Field(description="Arguments to pass to Python as plain tokens.")

    @property
    def title(self):
        if not self.args:
            return "Running Python"
        args = self.preview(strings.join(self.args, sep=" "), limit=20)
        return f"Running Python `{args}`"

    @property
    def content(self):
        command = strings.join(("python", *self.args))
        return [self.content_block(self.code_block(command, language="bash"))]


class Run(PythonProjectTool, Input):
    """Run Python in the selected project, with script paths relative to its root."""

    @ccp
    def Output(cls) -> type[PythonRunOutput]:
        return PythonRunOutput

    @classes
    def Validators(cls):
        return [*super().Validators, ValidArguments]

    @cached_property
    def expression(self):
        return ex.python(*self.args)


class ValidArguments(Run):
    async def validate(self):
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

