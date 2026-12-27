from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Self

from pydantic import Field, model_validator
from pydantic_ai import ModelRetry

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


class MoveOutput(Output):
    source: Exposed[Path]
    target: Exposed[Path]
    is_copy: Exposed[bool]

    @property
    def summary(self) -> str:
        action = "Copied" if self.is_copy else "Moved"
        return f"{action} '{self.source}' to '{self.target}'."

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.summary)]


class Input(InputBase):
    source: Annotated[Path, Permissions(Permissions.Read)] = Field(
        description="Existing file or directory to move or copy.",
    )
    target: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Destination path.",
    )
    is_copy: bool = Field(default=False, description="Copy the source instead of moving it.")

    @property
    def title(self) -> str:
        action = "Copying" if self.is_copy else "Moving"
        return f"{action} `{self.source.name}` to `{self.target.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [
            self.tool_location(self.source),
            self.tool_location(self.target),
        ]


class Move(Tool[Files], Input):
    """

    Move or copy a file or directory.

    """

    KIND = Kinds.MOVE

    @model_validator(mode="after")
    def resolve_move_source(self) -> Self:
        if not self.is_copy:
            self.source = self.resolve(self.source, Permissions(Permissions.Write))
        return self

    async def run(self) -> MoveOutput:
        if self.is_copy:
            operation = self.source.copy
        else:
            operation = self.source.move

        try:
            operation(self.target)
        except OSError as error:
            raise ModelRetry(str(error)) from error

        return MoveOutput(source=self.source, target=self.target, is_copy=self.is_copy)
