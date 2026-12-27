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
    path: Exposed[Path]

    @property
    def summary(self) -> str:
        return f"Created directory '{self.path}'."

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.summary)]


class Input(InputBase):
    path: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Path relative to the working directory.",
    )

    @property
    def title(self) -> str:
        return f"Creating directory `{self.path.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(self.path)]


class Mkdir(Tool[Files], Input):
    """

    Create one directory path.

    """

    KIND = Kinds.MOVE

    async def run(self) -> MkdirOutput:
        self.path.mkdirf()
        return MkdirOutput(path=self.path)
