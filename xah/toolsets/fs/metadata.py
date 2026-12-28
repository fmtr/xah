from __future__ import annotations

import grp
import pwd
from datetime import datetime, timezone
from enum import StrEnum, auto
from stat import filemode
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import Field

from corio import Path, strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.fs.permissions import Permissions
from xah.toolsets.fs.toolset import Files

if TYPE_CHECKING:
    from acp.schema import ToolCallLocation

    from xah.toolsets.base.projection.base import ProjectionContent


class FileType(StrEnum):
    """

    What kind of filesystem entry a path is.

    """

    DIRECTORY = auto()
    FILE = auto()
    SYMLINK = auto()
    OTHER = auto()

    @classmethod
    def of(cls, path: Path) -> Self:
        """

        Classify the filesystem entry the path names.

        """
        if path.is_symlink():
            return cls.SYMLINK
        if path.is_dir():
            return cls.DIRECTORY
        if path.is_file():
            return cls.FILE
        return cls.OTHER


class MetadataOutput(Output):
    """

    Filesystem metadata for one path.

    """

    path: Exposed[Path] = Field(description="Path the metadata describes.")
    file_type: Exposed[FileType] = Field(description="What kind of filesystem entry the path is.")
    size_bytes: Exposed[int] = Field(description="Size in bytes.")
    owner: Exposed[str] = Field(description="Owner name.")
    owner_id: int
    group: Exposed[str] = Field(description="Group name.")
    group_id: int
    permissions: Exposed[str] = Field(description="Permission bits in rwx form.")
    modified_at: Exposed[datetime] = Field(description="Last modification time.")

    @property
    def summary(self) -> str:
        """

        Human-readable block describing the entry.

        """
        return strings.trim(f"""
            Type: {self.file_type}
            Size: {self.size_bytes} bytes
            Owner: {self.owner} (uid {self.owner_id})
            Group: {self.group} (gid {self.group_id})
            Permissions: {self.permissions}
            Modified: {self.modified_at.isoformat()}
        """)

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the summary as a text block.

        """
        return [self.content_block(self.summary)]


class Input(InputBase):
    """

    The path whose metadata to read.

    """

    path: Annotated[Path, Permissions(Permissions.Read)] = Field(
        description="File or directory path relative to the working directory.",
    )

    @property
    def title(self) -> str:
        """

        Projected title for the metadata read.

        """
        return f"Reading filesystem metadata for `{self.path.name}`"

    @property
    def locations(self) -> list[ToolCallLocation]:
        """

        Location of the path being inspected.

        """
        return [self.tool_location(self.path)]


class Metadata(Tool[Files], Input):
    """

    Get metadata for a file or directory.

    """

    KIND = Kinds.READ

    @property
    def file_type(self) -> FileType:
        """

        Kind of the entry being inspected.

        """
        return FileType.of(self.path)

    async def run(self) -> MetadataOutput:
        """

        Read and assemble the entry's metadata.

        """
        metadata = self.path.lstat()
        owner = pwd.getpwuid(metadata.st_uid)
        group = grp.getgrgid(metadata.st_gid)
        modified_at = datetime.fromtimestamp(metadata.st_mtime, tz=timezone.utc)

        return MetadataOutput(
            path=self.path,
            file_type=self.file_type,
            size_bytes=metadata.st_size,
            owner=owner.pw_name,
            owner_id=metadata.st_uid,
            group=group.gr_name,
            group_id=metadata.st_gid,
            permissions=filemode(metadata.st_mode)[1:],
            modified_at=modified_at,
        )
