from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING, Annotated, ClassVar

from pydantic import Field
from pydantic_ai import ModelRetry

from corio import Path, strings
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.threshold import Threshold
from xah.toolsets.base.tool import Kinds, Tool, ValidationAbort
from xah.toolsets.fs.diff import Diff
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.similarity import SimilarityValidator
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class FileEditOutput(Output):
    """

    Result of one exact-string file edit.

    """

    path: Exposed[Path]
    old_text: str
    new_text: str
    occurrence_count: Exposed[int]
    location_line: Exposed[int]

    @property
    def summary(self) -> str:
        """

        One-line description of the replacement.

        """
        count = strings.suffix_plural(self.occurrence_count, "occurrence")
        return f"Edited {self.path}: replaced {count}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the applied edit as a diff.

        """
        diff = Diff(path=self.locations[0].path, old_text=self.old_text, new_text=self.new_text)
        return [diff.content]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the edited region.

        """
        return [self.tool_location(self.path, line=self.location_line)]


class Input(InputBase):
    """

    File and exact strings for one replacement.

    """

    path: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="File path relative to the working directory.",
    )
    old_text: str = Field(description="Exact text to replace.")
    new_text: str = Field(description="Replacement text.")
    replace_all: bool = Field(default=False, description="Replace every exact occurrence.")

    @property
    def title(self) -> str:
        """

        Projected title for the pending edit.

        """
        return f"Editing `{self.path.name}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the requested edit as a diff.

        """
        location = self.tool_location(self.path)
        diff = Diff(path=location.path, old_text=self.old_text, new_text=self.new_text)
        return [diff.content]

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the file being edited.

        """
        return [self.tool_location(self.path)]


class Edit(Tool[Files], Input):
    """

    Edit a file by exact string replacement.

    """

    KIND = Kinds.EDIT

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validators that reject bad edits and warn on near-identical ones.

        """
        return [ValidEdit, EditWarnings]

    @cached_property
    def current(self) -> str:
        """

        File text with newline normalization, within the size limit.

        """
        limit = Threshold.LOADED_FILE_BYTES
        with self.path.open('rb') as source:
            data = source.read(limit + 1)
        if len(data) > limit:
            raise ModelRetry(f"File '{self.path}' exceeds the {limit:,} byte edit limit.")
        return data.decode(errors='replace').replace('\r\n', '\n').replace('\r', '\n')

    @cached_property
    def updated(self) -> str:
        """

        File text with the replacement applied.

        """
        count = -1 if self.replace_all else 1
        return self.current.replace(self.old_text, self.new_text, count)

    async def run(self) -> FileEditOutput:
        """

        Write the updated text and report the edit.

        """
        occurrences = self.current.count(self.old_text)
        location_line = self.current[:self.current.index(self.old_text)].count("\n")
        self.path.write_text(self.updated)
        count = occurrences if self.replace_all else 1
        return FileEditOutput(
            path=self.path,
            old_text=self.old_text,
            new_text=self.new_text,
            occurrence_count=count,
            location_line=location_line,
        )


class ValidEdit(Edit):
    """

    Rejects edits whose target file or string cannot be applied.

    """

    async def validate(self) -> None:
        """

        Abort when the file or target string cannot be edited.

        """
        if not self.path.is_file():
            raise ValidationAbort(f'Path "{self.path}" does not exist.')
        if self.path.stat().st_size > Threshold.LOADED_FILE_BYTES:
            limit = f"{Threshold.LOADED_FILE_BYTES:,}"
            raise ValidationAbort(f"File '{self.path}' exceeds the {limit} byte edit limit.")
        if not self.old_text:
            raise ValidationAbort("Old text must not be empty.")

        occurrences = self.current.count(self.old_text)
        if not occurrences:
            raise ValidationAbort(f"String {self.old_text!r} not found in file")

        if occurrences > 1 and not self.replace_all:
            occurrence_count = strings.suffix_plural(occurrences, "time")
            raise ValidationAbort(
                f"String found {occurrence_count}. Use replace_all or provide more context."
            )


class EditWarnings(SimilarityValidator, Edit):
    """

    Warns when the edit strings are too similar to each other.

    """

    MESSAGE: ClassVar[str] = "Your old and new strings are {similarity}% similar. Replace only the smallest substring that changes."

    async def validate(self) -> None:
        """

        Record similarity warnings for the edit strings.

        """
        messages = self.similarity_warnings(self.old_text, self.new_text)
        self.messages.extend(messages)
