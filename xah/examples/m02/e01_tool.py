from random import randint

from pydantic import Field

from xah import Exposed, Tool
from xah.toolsets.base.output import Output


class AgeOutput(Output):
    user: Exposed[str]  # (1)!
    age: Exposed[int]  # (2)!


class AgeTool(Tool):
    """Use this tool to provide a randomly generated age for a named user."""
    # (3)!

    # (4)!
    user: str = Field(
        ...,
        description="The name of the user whose age you want to know.",  # (5)!
    )

    async def run(self) -> AgeOutput:
        # (6)!
        age = randint(1, 100)
        return AgeOutput(user=self.user, age=age)
