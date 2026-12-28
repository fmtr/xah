from functools import cached_property


from corio import strings
from corio.shell import arg, ex
from xah.toolsets.base.toolset import Toolset
from corio.shell.dsl.expression import Expression
from xah.toolsets.python.project import ProjectInput, PythonProjectTool


class Input(ProjectInput):
    """

    Project whose environment starts the REPL.

    """

    @property
    def title(self) -> str:
        """

        Projected title for the REPL start.

        """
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

    @classmethod
    def usage(cls, toolset: type[Toolset]) -> str:
        """

        Explain how to drive the REPL through the terminal tools.

        """
        from xah.toolsets.terminal.send import Send
        from xah.toolsets.terminal.status import Status
        from xah.toolsets.terminal.toolset import Terminals

        text = strings.trim(f"""
            After `tool.{toolset.get_name(cls)}`, pass the returned terminal ID and Python code to
            `tool.{Terminals.get_name(Send)}`. End an indented block with a blank line.
            The input receipt and logged code confirm delivery, not execution. If the result
            or next >>> prompt isn't visible, wait briefly and use `tool.{Terminals.get_name(Status)}`
            with the same ID rather than resending the code. Send exit() when finished.
        """)
        return text

    @property
    def launcher(self) -> Expression:
        """

        Interpreter expression used to start the session.

        """
        return ex.python

    @cached_property
    def expression(self) -> Expression:
        """

        Quiet interactive expression that starts the REPL.

        """
        return self.launcher(-arg.iq)
