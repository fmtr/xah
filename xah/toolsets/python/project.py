from typing import Annotated

from pydantic import Field

from corio import Path
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.terminal.base import TerminalTool


class ProjectInput(InputBase):
    """
    Select a project under the configured working directory.

    """
    project: Annotated[Path | None, Permissions(Permissions.Read)] = Field(
        default=None,
        description="Python project root relative to the current working directory.",
    )


class PythonProjectTool(TerminalTool):
    """
    Run from the selected project's root.

    """

    @property
    def cwd(self) -> Path:
        return self.project
