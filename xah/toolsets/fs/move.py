from __future__ import annotations

from contextlib import suppress
from os import stat_result
from stat import S_ISREG
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import Field, model_validator
from pydantic_ai import ModelRetry

from corio import Path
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
    """

    The resolved source, target and operation performed.

    """

    source: Exposed[Path]
    target: Exposed[Path]
    is_copy: Exposed[bool]

    @property
    def summary(self) -> str:
        """

        One-line description of the move or copy.

        """
        action = "Copied" if self.is_copy else "Moved"
        return f"{action} '{self.source}' to '{self.target}'."

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the summary as a text block.

        """
        return [self.content_block(self.summary)]


class Input(InputBase):
    """

    Source, destination and mode for one move or copy.

    """

    source: Annotated[Path, Permissions(Permissions.Read)] = Field(
        description="Existing file or directory to move or copy.",
    )
    target: Annotated[Path, Permissions(Permissions.Write)] = Field(
        description="Destination path.",
    )
    is_copy: bool = Field(default=False, description="Copy the source instead of moving it.")
    overwrite: bool = Field(
        default=False,
        description="Request approval to replace an existing regular file. Never replaces directories or symlinks.",
    )

    @property
    def title(self) -> str:
        """

        Projected title naming the source and destination.

        """
        action = "Copying" if self.is_copy else "Moving"
        return f"{action} `{self.source.name}` to `{self.target.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Locations of the source and destination.

        """
        return [
            self.tool_location(self.source),
            self.tool_location(self.target),
        ]


class Move(Tool[Files], Input):
    """

    Move or copy to an exact destination path. Replacing an existing regular
    file requires explicit overwrite and approval, even under Full policy.

    """

    KIND = Kinds.MOVE
    _replacement: stat_result | None = None
    _overwrite_approved: bool = False

    @model_validator(mode="after")
    def resolve_move_source(self) -> Self:
        """

        Require write permission on the source when moving.

        """
        if not self.is_copy:
            self.source = self.resolve(self.source, Permissions(Permissions.Write))
        return self

    @property
    def target_entry(self) -> stat_result | None:
        """

        Stat the destination without following links, if it exists.

        """
        with suppress(FileNotFoundError):
            return self.target.lstat()
        return None

    @property
    def source_is_regular(self) -> bool:
        """

        Whether the source is a plain regular file.

        """
        return self.source.is_file() and not self.source.is_symlink()

    async def validate(self) -> None:
        """

        Enforce overwrite rules and require approval to replace a file.

        """
        await super().validate()
        # A resumed call must use the instance that inspected the destination.
        if self.overwrite and self.ctx.tool_call_approved:
            raise ModelRetry("No pending overwrite request for this destination. Retry the call.")
        entry = self.target_entry
        if entry is None:
            return
        if not self.overwrite:
            raise ModelRetry(f"Destination '{self.target}' already exists. Use a new path or request overwrite.")
        if not (S_ISREG(entry.st_mode) and self.source_is_regular):
            raise ModelRetry("Overwrite requires a regular source and destination file, not directories or links.")
        if self.source.samefile(self.target):
            raise ModelRetry("Source and destination are the same file.")

        self._replacement = entry
        self.validation.approval = True
        self.validation.messages.approval.append(f"This will replace the existing file '{self.target}'.")

    def replacement_is_current(self, entry: stat_result | None) -> bool:
        """

        Whether the destination is still the entry seen at validation.

        """
        expected = self._replacement
        return (
            entry is not None
            and expected is not None
            and (entry.st_dev, entry.st_ino, entry.st_ctime_ns)
            == (expected.st_dev, expected.st_ino, expected.st_ctime_ns)
        )

    async def after_approval(self) -> None:
        """

        Mark the approved overwrite once the user accepts.

        """
        # The retained instance still holds the pre-approval RunContext.
        self._overwrite_approved = self._replacement is not None

    async def run(self) -> MoveOutput:
        """

        Move or copy the source, re-checking overwrite safety.

        """
        entry = self.target_entry
        if entry is not None and not self._overwrite_approved:
            raise ModelRetry(f"Destination '{self.target}' already exists and has no overwrite approval.")
        if self._replacement is not None and not (self.replacement_is_current(entry) and self.source_is_regular):
            raise ModelRetry("Source or destination changed while awaiting approval. Retry the call.")

        try:
            if entry is None:
                operation = self.source.copy if self.is_copy else self.source.move
                operation(self.target)
            elif self.is_copy:
                # Replace the entry rather than writing through any hard links to it.
                with TemporaryDirectory(dir=self.target.parent) as directory:
                    staged = self.source.copy(Path(directory) / self.target.name, follow_symlinks=False)
                    if (
                        not staged.is_file()
                        or staged.is_symlink()
                        or not self.replacement_is_current(self.target_entry)
                    ):
                        raise ModelRetry("Source or destination changed during overwrite. Retry the call.")
                    staged.replace(self.target)
            else:
                self.source.replace(self.target)
        except OSError as error:
            raise ModelRetry(str(error)) from error

        return MoveOutput(source=self.source, target=self.target, is_copy=self.is_copy)
