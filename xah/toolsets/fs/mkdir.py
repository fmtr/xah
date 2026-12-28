from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from corio import Path
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class MkdirOutput(Output):
    """

    The directory path that was created.

    """

    path: Exposed[Path]

    @property
    def summary(self) -> str:
        """

        One-line description of the created directory.

        """
        return f"Created directory '{self.path}'."

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the summary as a text block.

        """
        return [self.content_block(self.summary)]


class Input(InputBase):
    """

    Directory path to create.

    """

    path: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Path relative to the working directory.",
    )

    @property
    def title(self) -> str:
        """

        Projected title for the directory creation.

        """
        return f"Creating directory `{self.path.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the directory being created.

        """
        return [self.tool_location(self.path)]


class Mkdir(Tool[Files], Input):
    """

    Create one directory path.

    """

    KIND = Kinds.MOVE

    async def run(self) -> MkdirOutput:
        """

        Create the directory path.

        """
        self.path.mkdirf()
        return MkdirOutput(path=self.path)
