from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Path
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.metadata import FileType
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class RemoveOutput(Output):
    path: Exposed[Path]
    item_type: Exposed[FileType]

    @property
    def summary(self) -> str:
        return f"{self.item_type.title()} '{self.path}' successfully deleted."

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.summary)]


class Input(InputBase):
    path: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Path relative to the working directory.",
    )

    @property
    def title(self) -> str:
        return f"Removing `{self.path.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(self.path)]


class Remove(Tool[Files], Input):
    """

    Remove one file or directory path.

    """

    KIND = Kinds.DELETE

    async def run(self) -> RemoveOutput:
        item_type = FileType.of(self.path)
        if item_type is FileType.OTHER:
            raise ModelRetry(f"Path '{self.path}' does not exist.")

        if item_type is FileType.DIRECTORY:
            self.path.rmtree()
        else:
            self.path.unlink()

        return RemoveOutput(path=self.path, item_type=item_type)
