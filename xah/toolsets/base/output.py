from __future__ import annotations

from enum import StrEnum, auto
from typing import Any

from acp.schema import ToolCallLocation, ToolCallStatus
from pydantic import Field
from pydantic.json_schema import SkipJsonSchema
from pydantic_acp.projection import ToolProjection as AcpToolProjection

from corio import Constants, dm, strings
from xah.toolsets.base.projection.base import InputOutputBase, ProjectionContent
from xah.toolsets.base.projection.input import ProjectionRequestInput
from xah.toolsets.base.projection.output import ProjectionRequestOutput


class Status(StrEnum):
    """

    Lifecycle state reported by a tool result.

    """

    IN_PROGRESS = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


class Output(InputOutputBase, dm.Base):
    """

    Base class for structured tool results and their projections.

    """

    call_id: SkipJsonSchema[str | None] = Field(default=None, exclude=True)
    request: SkipJsonSchema[ProjectionRequestOutput | None] = Field(
        default=None,
        exclude=True,
    )

    @property
    def output_repr(self) -> str:
        """

        Short preview of the serialized result.

        """
        return self.preview(self.serialized_text, limit=100)

    @property
    def title(self) -> str:
        """

        Projected title combining the input title and status.

        """
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} `{self.status}`"

    @property
    def content(self) -> list[ProjectionContent]:
        content = self.content_block(self.code_block(self.serialized_text, language="json"))
        return [content]

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        return self.request.input.locations

    @property
    def status(self) -> ToolCallStatus | None:
        return self.request.status

    @property
    def projection(self) -> AcpToolProjection:
        return AcpToolProjection(
            content=self.content,
            locations=self.projected_locations,
            title=self.title,
            status=self.status,
        )

    @classmethod
    def from_result(cls, result: Any) -> Output:
        if isinstance(result, str):
            return OutputString(output=result)
        return result

class OutputString(Output):
    """

    Plain-text tool result.

    """

    output: str

    @property
    def serialized_text(self) -> str:
        return self.output

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.output)]


class InvalidInputOutput(Output):
    """

    Fallback output used when tool input validation fails.

    """

    request: SkipJsonSchema[ProjectionRequestInput | None] = Field(
        default=None,
        exclude=True,
    )

    @property
    def title(self) -> str:
        return f"{self.request.tool_name} [INVALID CALL]"

    @property
    def content(self) -> list[ProjectionContent]:
        text = f"{self.request.tool_name}: {self.request.raw_input}"
        return [self.content_block(text)]

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        return None

    @property
    def status(self) -> ToolCallStatus | None:
        return None



class ProjectionErrorOutput(Output):
    """

    Reports a failure while projecting a tool call or result.

    """

    request: SkipJsonSchema[ProjectionRequestInput | ProjectionRequestOutput | None] = Field(
        default=None,
        exclude=True,
    )
    stack_trace: str

    @property
    def title(self) -> str:
        return f"{self.request.tool_name} [PROJECTION ERROR]"

    @property
    def content(self) -> list[ProjectionContent]:
        tool_name = f"tool_name: {self.request.tool_name}"
        raw_args = f"raw_args: {self.request.raw_input!r}"
        stack_trace = self.code_block(self.stack_trace, language="pytb")
        text = strings.trim(
            f"""
            {tool_name}
            {raw_args}
            """,
            stack_trace,
        )
        return [self.content_block(text)]

    @property
    def locations(self) -> list[ToolCallLocation] | None:
        return None

    @property
    def status(self) -> ToolCallStatus | None:
        if isinstance(self.request, ProjectionRequestOutput):
            return self.request.status
        return None
