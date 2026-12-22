from functools import cached_property

from corio.shell import arg, ex
from corio.shell.dsl.expression import Expression
from xah.toolsets.python.project import ProjectInput, PythonProjectTool


class Input(ProjectInput):
    @property
    def title(self) -> str:
        return "Starting Python REPL"


class REPL(PythonProjectTool, Input):
    """

    Start a persistent Python REPL in the selected project environment. Use the
    returned terminal ID with the terminal tools to send all Python commands,
    inspect output and close the session when finished.

    Reuse existing REPLs instead of repeating setup in new sessions. Define functions
    once and call them with different arguments. Start fresh when testing changes
    to already imported modules.

    """

    @property
    def launcher(self) -> Expression:
        return ex.python

    @cached_property
    def expression(self) -> Expression:
        return self.launcher(-arg.iq)
