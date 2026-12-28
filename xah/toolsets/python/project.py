from typing import Annotated

from pydantic import Field

from corio import Path
from xah.class_collections import classes
from xah.settings import DEFAULT_VENV
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Tool
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.python.toolset import Python
from xah.toolsets.terminal.base import TerminalTool


class ProjectInput(InputBase):
    """

    Select a project under the configured working directory.

    """

    project: Annotated[Path | None, Permissions(Permissions.Read)] = Field(
        default=None,
        description="Python project root relative to the current working directory.",
    )


class EnsureVenv(Tool[Python], ProjectInput):
    """

    Validator requiring a usable virtual environment for the selected project.

    """

    async def validate(self) -> None:
        """

        Report a missing or malformed project virtualenv.

        """
        venv = self.project / DEFAULT_VENV
        errors = self.validation.messages.errors
        if not venv.exists() and not venv.is_symlink():
            errors.append(self.toolset.venv_error(venv, missing=True))
            return
        if not (venv / 'pyvenv.cfg').is_file() or not (venv / 'bin/python').is_file():
            errors.append(self.toolset.venv_error(venv, missing=False))


class PythonProjectTool(TerminalTool[Python]):
    """

    Run from the selected project's root.

    """

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator requiring a usable project virtualenv.

        """
        return [EnsureVenv]

    @property
    def cwd(self) -> Path:
        """

        Run from the selected project root.

        """
        return self.project
