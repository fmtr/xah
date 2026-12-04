from cached_classproperty import cached_classproperty
from pydantic import Field

from xah import Tool, Toolset, classes
from xah.toolsets.base.tool import ToolState


class Recall(Tool):
    """Look up a person's recorded fact."""

    person: str

    @cached_classproperty
    def State(cls):
        class State(ToolState):
            facts: dict[str, str] = Field(default_factory=dict)  # (1)!

        return State

    async def run(self):
        return self.state.facts.get(self.person, 'No fact recorded.')  # (2)!


class NotebookTools(Toolset):
    @classes
    def Tools(cls):
        return [Recall]
