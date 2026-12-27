from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Constants, Path, dm, strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.diff import Diff
from xah.toolsets.fs.file import FileTool
from xah.toolsets.fs.lines import LineReader, LineSpan
from xah.toolsets.fs.permissions import Permissions

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class ReadLineData(dm.Base):
    number: Exposed[int] = Field(description='One-based line number in the original file.')
    text: Exposed[str] = Field(description='Line content without the line ending.')


class FileReadOutput(Output):
    path: Exposed[Path] = Field(description='Absolute path of the file read.')
    lines: Exposed[list[ReadLineData]] = Field(description='Requested range in file order, not the entire file.')

    @property
    def text(self) -> Exposed[str]:
        """

        The read lines joined without their line numbers.

        """
        return "\n".join(line.text for line in self.lines)

    @property
    def numbered(self) -> str:
        if not self.lines:
            return ""

        width = len(str(self.lines[-1].number))
        return "\n".join(f"{line.number:{width}d}:{line.text}" for line in self.lines)

    @property
    def title(self) -> str:
        preview = self.inline_code(self.preview(self.numbered, limit=20))
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {preview} {Constants.ARROW_RIGHT} {self.inline_code(str(self.status))}"

    @property
    def content(self) -> list[ProjectionContent]:
        diff = Diff(path=self.locations[0].path, old_text="", new_text=self.numbered)
        return [diff.content]

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(self.path, line=self.first_line)]

    @property
    def first_line(self) -> int | None:
        if self.lines:
            return self.lines[0].number - 1
        return None


class Input(InputBase):
    @property
    def title(self) -> str:
        line_count = strings.suffix_plural(self.limit, "line")
        return f"Reading {line_count} from `{self.path.name}`"

    @property
    def location_line(self) -> int | None:
        return self.offset if self.offset >= 0 else None

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(self.path, line=self.location_line)]

    path: Annotated[Path, Permissions(Permissions.Read)] = Field(
        description="File path relative to the working directory.",
    )
    offset: int = Field(
        default=0,
        description="Zero-based line offset. To read the tail, use negative values, e.g. -10 returns the last 10 lines.",
    )
    limit: int = Field(
        default=50,
        gt=0,
        le=500,
        description="Maximum number of lines to return.",
    )


class Read(FileTool, Input):
    """

    Read file content with line numbers.

    """

    KIND = Kinds.READ

    async def run(self) -> FileReadOutput:
        reader = LineReader(self.path)
        total_line_count = reader.count()

        start_offset = self.offset
        if self.offset < 0:
            start_offset = max(total_line_count + self.offset, 0)

        is_empty_file_start = total_line_count == 0 and self.offset == 0
        is_past_file = self.offset >= total_line_count and self.offset >= 0
        if is_past_file and not is_empty_file_start:
            line_count = strings.suffix_plural(total_line_count, "line")
            message = f"Offset {self.offset} exceeds the file length of {line_count}."
            raise ModelRetry(message)

        window = reader.window(LineSpan(offset=start_offset, limit=self.limit))
        if window.oversized:
            raise ModelRetry(self.oversized_message(window.oversized))
        if window.is_buffer_limited:
            raise ModelRetry(self.buffer_message(window.lines[-1].number))

        lines = [ReadLineData(number=line.number, text=line.text) for line in window.lines]
        return FileReadOutput(path=self.path, lines=lines)

    @staticmethod
    def oversized_message(numbers: list[int]) -> str:
        listed = ", ".join(str(number) for number in numbers)
        return (
            f"Lines {listed} exceed the {Threshold.READ_LINE_CHARS:,} character line limit. "
            "Use ReadLine with a character range to read them."
        )

    @staticmethod
    def buffer_message(last_number: int) -> str:
        return (
            f"The requested range exceeds the {Threshold.READ_BUFFER_CHARS:,} character read limit, "
            f"which fits through line {last_number}. Retry with a smaller limit or offset."
        )
