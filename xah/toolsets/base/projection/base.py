from contextlib import suppress
from stat import S_ISREG
from typing import Any

from acp.schema import (
    ContentToolCallContent,
    FileEditToolCallContent,
    ResourceContentBlock,
    TerminalToolCallContent,
    TextContentBlock,
    ToolCallLocation,
)

from corio import Path, jsn, strings
from xah.toolsets.base.threshold import Threshold


type ProjectionContent = ContentToolCallContent | FileEditToolCallContent | TerminalToolCallContent


class InputOutputBase:
    """

    Shared projection helpers for tool input and output models.

    """

    @staticmethod
    def is_navigable(path: Path) -> bool:
        """

        Whether a path is worth advertising as a location.

        """
        # New files can be advertised before the write completes.
        with suppress(FileNotFoundError):
            info = path.stat()
            return S_ISREG(info.st_mode) and info.st_size <= Threshold.LOCATION_FILE_BYTES
        return True

    @property
    def projected_locations(self) -> list[ToolCallLocation]:
        """

        Filter declared locations down to navigable ones.

        """
        # An explicit empty list prevents ACP from inferring paths from raw input.
        return [loc for loc in self.locations or [] if self.is_navigable(Path(loc.path))]

    @property
    def serialized(self) -> Any:
        """

        JSON-mode dump of the model.

        """
        return self.model_dump(mode="json")

    @property
    def serialized_text(self) -> str:
        """

        Serialized model rendered as JSON text.

        """
        return jsn.to_json(self.serialized)

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        """

        Declared file locations, none by default.

        """
        return None

    def tool_location(
        self,
        path: str | Path,
        *,
        line: int | None = None,
    ) -> ToolCallLocation:
        """

        Build a location, resolving relative paths against the request cwd.

        """
        path = Path(path)
        if not path.is_absolute() and self.request.cwd is not None:
            path = Path(self.request.cwd) / path
        return ToolCallLocation(path=str(path.resolve()), line=line)

    @staticmethod
    def content_block(text: str) -> ContentToolCallContent:
        """

        Wrap text as a tool-call content block.

        """
        return ContentToolCallContent(
            type="content",
            content=TextContentBlock(type="text", text=text),
        )

    @staticmethod
    def resource_link_content(
        uri: str,
        *,
        name: str,
        title: str,
    ) -> ContentToolCallContent:
        """

        Wrap a URI as a resource-link content block.

        """
        resource = ResourceContentBlock(
            type="resource_link",
            uri=uri,
            name=name,
            title=title,
        )
        return ContentToolCallContent(type="content", content=resource)

    @staticmethod
    def inline_code(text: str) -> str:
        """

        Fence text inline with a backtick run that cannot collide.

        """
        fence = "`"
        while fence in text:
            fence += "`"
        return f"{fence}{text}{fence}"

    @staticmethod
    def code_block(text: str, *, language: str | None = None) -> str:
        """

        Wrap text in a fenced code block with an optional language.

        """
        fence = "```"
        while fence in text:
            fence += "`"
        language_label = language or ""
        return f"{fence}{language_label}\n{text}\n{fence}"

    @staticmethod
    def preview(text: str, *, limit: int) -> str:
        return strings.truncate_mid(text, limit, flatten_text=True)
