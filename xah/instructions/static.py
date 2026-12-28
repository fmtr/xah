from xah.instructions.base import Instruction


class Static(Instruction):
    """

    Return the instructions the harness class defines directly.

    """

    async def run(self) -> str:
        """

        Return the harness class's own instructions.

        """
        return self.harness_type.instructions
