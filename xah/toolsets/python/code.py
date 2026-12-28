from functools import cached_property

from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from xah.toolsets.python.project import PythonProjectTool


class PythonCode(PythonProjectTool):
    """

    Run a tool-provided Python source fragment in the current environment.

    """

    @property
    def code_args(self) -> tuple[str, ...]:
        """

        Extra arguments passed to the code fragment.

        """
        return ()

    @cached_property
    def expression(self) -> Expression:
        """

        Shell expression running the fragment with the project interpreter.

        """
        return ex.python(-arg.c + self.code, *self.code_args)
