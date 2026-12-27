from random import choice

from xah import Exposed
from xah.examples.m02.e01_tool import AgeTool
from xah.toolsets.base.output import Output


class PetOutput(Output):
    user: Exposed[str]
    pet: Exposed[str]  # (1)!


# (2)!
class PetTool(AgeTool):
    """Return a randomly chosen pet for a user."""

    # (3)!
    async def run(self) -> PetOutput:
        pet = choice(["cat", "otter", "axolotl"])
        return PetOutput(user=self.user, pet=pet)
