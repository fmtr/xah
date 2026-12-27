from cached_classproperty import cached_classproperty
from pydantic import Field

from xah import Exposed, Tool, Toolset, classes
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import ToolState


class RecallOutput(Output):
    person: Exposed[str]
    fact: Exposed[str | None] = Field(
        default=None,
        description="The recorded fact, when one exists.",
    )  # (1)!


class Recall(Tool):
    """Look up a person's recorded fact."""

    person: str

    @cached_classproperty
    def State(cls):
        class State(ToolState):
            facts: dict[str, str] = Field(default_factory=dict)  # (2)!

        return State

    async def run(self) -> RecallOutput:
        fact = self.state.facts.get(self.person)  # (3)!
        return RecallOutput(person=self.person, fact=fact)


class NotebookTools(Toolset):
    @classes
    def Tools(cls):
        return [Recall]
