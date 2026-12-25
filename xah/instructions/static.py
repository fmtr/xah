from xah.instructions.base import Instruction


class Static(Instruction):
    """

    Return the instructions the harness class defines directly.

    """

    async def run(self) -> str:
        return self.harness_type.instructions
