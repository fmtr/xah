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
        """

        Combined length of the old and new text.

        """
        return len(self.old_text) + len(self.new_text)

    @property
    def is_oversized(self) -> bool:
        """

        Whether the diff exceeds the projection limit.

        """
        return self.size > Threshold.DIFF_CHARS

    @property
    def content(self) -> ProjectionContent:
        """

        Project the diff, or a note when it is too large.

        """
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
        """

        Project the oversize note as a text block.

        """
        return ContentToolCallContent(type="content", content=TextContentBlock(type="text", text=self.note))

    @property
    def note(self) -> str:
        """

        Explain why the preview is unavailable.

        """
        return (
            f"Diff preview omitted for {self.path}: the before and after text totals "
            f"{self.size:,} characters (preview limit: {Threshold.DIFF_CHARS:,})."
        )
