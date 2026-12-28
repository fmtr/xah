from __future__ import annotations

from typing import Self

from pydantic import model_validator

from corio import Path
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.fs.toolset import Files


class FileTool(Tool[Files]):
    """

    Base for tools that operate on a single file.

    """

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validators applied to every single-file tool call.

        """
        return [SecretValidator]

    @model_validator(mode="after")
    def require_file(self) -> Self:
        """

        Reject paths that name a directory.

        """
        if self.path.is_dir():
            raise ValueError(f"'{self.path}' is a directory")
        return self


class SecretValidator(FileTool):
    """

    Requires approval before a configured secrets file is accessed.

    """

    path: Path

    def is_secret(self) -> bool:
        """

        Whether the path matches a configured secrets glob.

        """
        return any(self.path.match(glob) for glob in self.ctx.deps.settings.path.secrets)

    async def validate(self) -> None:
        """

        Require approval when the file is a configured secrets file.

        """
        if not self.is_secret():
            return

        self.validation.approval = True
        self.validation.messages.approval.append(
            f'Accessing secrets file: "{self.path}"'
        )
