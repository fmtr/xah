from pydantic import Field
from pydantic.json_schema import SkipJsonSchema
from pydantic_acp.projection import ToolProjection as AcpToolProjection

from corio import dm
from xah.toolsets.base.projection.base import InputOutputBase, ProjectionContent
from xah.toolsets.base.projection.input import ProjectionRequestInput


class Input(InputOutputBase, dm.Base):
    """

    Base for tool input models and their request projections.

    """

    request: SkipJsonSchema[ProjectionRequestInput | None] = Field(
        default=None,
        exclude=True,
    )

    @property
    def title(self) -> str:
        """

        One-line projected title naming the tool and its input.

        """
        serialized = self.preview(self.serialized_text, limit=20)
        return f"{self.request.tool_name}({self.inline_code(serialized)})"

    @property
    def content(self) -> list[ProjectionContent] | None:
        """

        Projected content blocks, none by default.

        """
        return None

    @property
    def projection(self) -> AcpToolProjection:
        """

        Build the ACP tool-call projection for this input.

        """
        return AcpToolProjection(
            content=self.content,
            locations=self.projected_locations,
            title=self.title,
        )
