from pydantic import Field

from xah.class_collections import classes
from xah.toolsets.base.input import Input
from xah.toolsets.base.output import Output
from xah.toolsets.base.projection.base import ProjectionContent
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset


class ProgressInput(Input):
    value: str = Field(description="Value echoed back by the tool.")


class ProgressTool(Tool, ProgressInput):
    async def run(self) -> str:
        return self.value


class StructuredOutput(Output):
    count: int = Field(description="Number of records returned by the tool.")

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(f"RECORDS-{self.count}")]


class ProgressToolset(Toolset):
    @classes
    def Tools(cls):
        return [ProgressTool]


def test_project_progress_projects_a_plain_string_result():
    payload = "PLAIN-RESULT-9F3"

    projection = ProgressToolset.project_progress(
        ProgressToolset.get_name(ProgressTool),
        raw_input={"value": "alpha"},
        raw_output=payload,
        serialized_output=payload,
        status="completed",
    )

    assert projection is not None
    assert projection.status == "completed"
    assert projection.content[0].content.text == payload
    assert ProgressToolset.get_name(ProgressTool) in projection.title


def test_project_progress_keeps_a_structured_output_projection():
    projection = ProgressToolset.project_progress(
        ProgressToolset.get_name(ProgressTool),
        raw_input={"value": "alpha"},
        raw_output=StructuredOutput(count=7),
        serialized_output='{"count": 7}',
        status="completed",
    )

    assert projection.content[0].content.text == "RECORDS-7"


def test_project_progress_returns_none_for_an_unknown_tool():
    projection = ProgressToolset.project_progress(
        "ProgressToolset-Missing",
        raw_input={"value": "alpha"},
        raw_output="anything",
        serialized_output="anything",
        status="completed",
    )

    assert projection is None


def test_project_progress_returns_none_for_invalid_input():
    projection = ProgressToolset.project_progress(
        ProgressToolset.get_name(ProgressTool),
        raw_input={"unexpected": True},
        raw_output="anything",
        serialized_output="anything",
        status="completed",
    )

    assert projection is None
