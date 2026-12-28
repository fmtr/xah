from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, ClassVar

from pydantic import Field

from corio import Path, strings
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.diff import Diff
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.similarity import SimilarityValidator
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class FileWriteOutput(Output):
    """

    Result of writing text to one file.

    """

    path: Exposed[Path]
    text: str

    @property
    def line_count(self) -> Exposed[int]:
        """

        Number of lines written.

        """
        return len(self.text.splitlines())

    @property
    def summary(self) -> str:
        """

        One-line description of the written file.

        """
        line_count = strings.suffix_plural(self.line_count, "line")
        return f"Wrote {line_count} to {self.path}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the written text as an added-text diff.

        """
        diff = Diff(path=self.locations[0].path, old_text="", new_text=self.text)
        return [diff.content]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the written file.

        """
        return [self.tool_location(self.path)]


class Input(InputBase):
    """

    Destination path and text to write.

    """

    path: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Destination path relative to the working directory.",
    )
    text: str = Field(description="Text to write to the file.")

    @property
    def title(self) -> str:
        """

        Projected title naming the destination and line count.

        """
        line_count = strings.suffix_plural(len(self.text.splitlines()), "line")
        return f"Writing {line_count} to `{self.path.name}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the pending write as an added-text diff.

        """
        location = self.tool_location(self.path)
        return [Diff(path=location.path, old_text="", new_text=self.text).content]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the destination file.

        """
        return [self.tool_location(self.path)]


class Write(Tool[Files], Input):
    """

    Write text to a file.

    """

    KIND = Kinds.MOVE

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validators that warn on near-identical overwrites.

        """
        return [WriteWarnings]

    async def run(self) -> FileWriteOutput:
        """

        Create parent directories and write the text.

        """
        self.path.parent.mkdirf()
        self.path.write_text(self.text)
        return FileWriteOutput(path=self.path, text=self.text)


class WriteWarnings(SimilarityValidator, Write):
    """

    Warns when an overwrite replaces highly similar content.

    """

    MESSAGE: ClassVar[str] = (
        "You are overwriting a file with {similarity}% similar content. "
        "Use partial reads and edits for small changes."
    )

    async def validate(self) -> None:
        """

        Warn when overwriting a similar existing file.

        """
        if not self.path.is_file():
            return
        if self.path.stat().st_size > Threshold.LOADED_FILE_BYTES:
            return

        current = self.path.read_text(errors="replace")
        self.messages.extend(self.similarity_warnings(current, self.text))
