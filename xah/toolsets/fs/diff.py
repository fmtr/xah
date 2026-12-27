from __future__ import annotations

from typing import TYPE_CHECKING

from acp.schema import ContentToolCallContent, FileEditToolCallContent, TextContentBlock

from corio import dm
from xah.toolsets.base.threshold import Threshold

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class Diff(dm.Base):
    """

    A projected file diff that is replaced by a note when too large to send.

    """

    path: str
    old_text: str
    new_text: str

    @property
    def size(self) -> int:
        return len(self.old_text) + len(self.new_text)

    @property
    def is_oversized(self) -> bool:
        return self.size > Threshold.DIFF_CHARS

    @property
    def content(self) -> ProjectionContent:
        if not self.is_oversized:
            return FileEditToolCallContent(
                type="diff",
                path=self.path,
                old_text=self.old_text,
                new_text=self.new_text,
            )

        return self.note_block

    @property
    def note_block(self) -> ProjectionContent:
        return ContentToolCallContent(type="content", content=TextContentBlock(type="text", text=self.note))

    @property
    def note(self) -> str:
        return (
            f"Skipped a {self.size:,} character diff for {self.path}, "
            f"which exceeds the {Threshold.DIFF_CHARS:,} character projection limit."
        )
