from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, ClassVar

from acp.schema import FileEditToolCallContent
from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Constants, Path, dm, strings
from corio.function import ccp, cp
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.fs.file import FileTool
from xah.toolsets.fs.permissions import Permissions

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class ReadLineData(dm.Base):
    number: Exposed[int]
    text: Exposed[str]


class FileReadOutput(Output):
    path: Exposed[Path]
    lines: Exposed[list[ReadLineData]]
    number_width: int

    @property
    def agent(self) -> str:
        return "\n".join(
            f"{line.number:0{self.number_width}d}:{line.text}"
            for line in self.lines
        )

    @property
    def text(self) -> Exposed[str]:
        return "\n".join(line.text for line in self.lines)

    @property
    def title(self) -> str:
        preview = self.inline_code(self.preview(self.agent, limit=20))
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {preview} {Constants.ARROW_RIGHT} {self.inline_code(str(self.status))}"

    @property
    def content(self) -> list[ProjectionContent]:
        return [
            FileEditToolCallContent(
                type="diff",
                path=self.locations[0].path,
                old_text="",
                new_text=self.agent,
            ),
        ]

    @property
    def locations(self) -> list[ToolCallLocation]:
        return [self.tool_location(self.path, line=self.first_line)]

    @property
    def first_line(self) -> int | None:
        if self.lines:
            return self.lines[0].number - 1
        return None


class Line(dm.Base):
    raw: str
    num: int
    max: int

    @cp
    def stripped(self) -> str:
        return self.raw.rstrip("\r\n")

    @cp
    def truncation(self) -> strings.Truncation:
        return strings.truncate_mid(
            self.stripped,
            self.max,
            flatten_text=False,
            return_type=strings.Truncation,
        )

    @cp
    def text(self) -> str:
        return self.truncation.text

    @cp
    def is_truncated(self) -> bool:
        return self.truncation.was_truncated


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

    MAX_LINE_LENGTH: ClassVar[int] = Threshold.READ_LINE_CHARS
    MAX_OUTPUT_LENGTH: ClassVar[int] = Threshold.INLINE_OUTPUT_CHARS
    EXTERNALIZE_OUTPUT: ClassVar[bool] = False

    async def run(self) -> FileReadOutput:
        with self.path.open(errors="replace") as file:
            total_line_count = sum(1 for _ in file)

        start_offset = self.offset
        if self.offset < 0:
            start_offset = max(total_line_count + self.offset, 0)

        is_empty_file_start = total_line_count == 0 and self.offset == 0
        is_past_file = self.offset >= total_line_count and self.offset >= 0
        if is_past_file and not is_empty_file_start:
            line_count = strings.suffix_plural(total_line_count, "line")
            message = f"Offset {self.offset} exceeds the file length of {line_count}."
            raise ModelRetry(message)

        lines = {}
        truncated_lines = []
        output_limit = Threshold.READ_RESULT_CHARS if self.toolset.structured_results else self.MAX_OUTPUT_LENGTH
        output_length = 0
        output_limit_reached = False
        omitted_line_count = 0

        with self.path.open(errors="replace") as file:
            for number, raw_line in enumerate(file, 1):
                if number <= start_offset:
                    continue
                if number > start_offset + self.limit:
                    continue
                if output_limit_reached:
                    omitted_line_count += 1
                    continue

                line = Line(raw=raw_line, num=number, max=self.MAX_LINE_LENGTH)
                if line.is_truncated:
                    truncated_lines.append(line.num)

                if output_length + len(line.text) > output_limit:
                    output_limit_reached = True
                    omitted_line_count += 1
                    continue

                lines[line.num] = line
                output_length += len(line.text)

        width = len(str(total_line_count)) or 1
        if truncated_lines:
            line_numbers = strings.join_natural(str(number) for number in truncated_lines)
            line_count = strings.suffix_plural(len(truncated_lines), "line")
            message = strings.Mask("{line_count} ({line_numbers}) exceeded the per-line display limit; truncation was applied.").format(line_count=line_count, line_numbers=line_numbers)
            self.feedback(str(message))

        if output_limit_reached:
            line_count = strings.suffix_plural(omitted_line_count, "line")
            message = strings.Mask("Not all lines were shown because the file contains extremely long lines; {line_count} were omitted.").format(line_count=line_count)
            self.feedback(str(message))

        remaining = total_line_count - (start_offset + self.limit)
        if not output_limit_reached and remaining > 0:
            remaining_count = strings.suffix_plural(remaining, "line")
            self.feedback(f"The file contains {remaining_count} beyond the displayed range.")

        read_lines = [
            ReadLineData(number=line.num, text=line.text)
            for line in lines.values()
        ]
        return FileReadOutput(path=self.path, lines=read_lines, number_width=width)
