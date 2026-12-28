from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Path, strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.file import FileTool
from xah.toolsets.fs.lines import LineReader, LineSpan
from xah.toolsets.fs.permissions import Permissions

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class ReadLineOutput(Output):
    """

    A character range from one line and what remains after it.

    """

    line_number: Exposed[int]
    text: Exposed[str] = Field(description="The requested character range of the line.")
    remaining: Exposed[int] = Field(
        description="Characters after the returned range, or zero at the end of the line.",
    )

    @property
    def summary(self) -> str:
        """

        Line number and read text on one line.

        """
        return f"{self.line_number}:{self.text}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the summary as a text block.

        """
        return [self.content_block(self.summary)]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the read line.

        """
        return [
            self.tool_location(
                self.request.input.path,
                line=self.line_number - 1,
            ),
        ]


class Input(InputBase):
    """

    One line and character range to read.

    """

    path: Annotated[Path, Permissions(Permissions.Read)] = Field(
        description="File path relative to the working directory.",
    )
    line_number: int = Field(
        ge=1,
        description="One-based line number to read.",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Zero-based character offset within the line.",
    )
    limit: int = Field(
        default=Threshold.READ_LINE_CHARS,
        gt=0,
        le=Threshold.READ_LINE_CHARS,
        description="Maximum number of characters to return.",
    )

    @property
    def title(self) -> str:
        """

        Projected title naming the line and file.

        """
        return f"Reading line {self.line_number} from `{self.path.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the line being read.

        """
        return [self.tool_location(self.path, line=self.line_number - 1)]


class ReadLine(FileTool, Input):
    """

    Read a bounded character range from a single line in a file.

    Only to be used in niche cases where a single, very long line contains important content, but truncated by other tools.

    """

    KIND = Kinds.READ

    async def run(self) -> ReadLineOutput:
        """

        Read the requested character range from one line.

        """
        reader = LineReader(self.path)
        span = LineSpan(offset=self.offset, limit=self.limit)
        line_range = reader.line_range(self.line_number, span)
        if line_range is None:
            line_count = strings.suffix_plural(reader.count(), "line")
            raise ModelRetry(f"Line {self.line_number} does not exist in '{self.path}', which contains {line_count}.")

        return ReadLineOutput(
            line_number=self.line_number,
            text=line_range.text,
            remaining=line_range.remaining,
        )
