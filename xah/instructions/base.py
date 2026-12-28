from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic_ai import RunContext

    from xah.harness.base import Harness
    from xah.harness.deps import HarnessAgentDeps


class Instruction:
    """

    One source of instructions injected into an agent's context.

    """

    def __init__(self, *, ctx: RunContext[HarnessAgentDeps], harness_type: type[Harness]) -> None:
        """

        Bind the instruction to a run context and harness type.

        """
        self.ctx = ctx
        self.harness_type = harness_type

    async def run(self) -> str | list[str]:
        """

        Return the passages this instruction contributes.

        """
        raise NotImplementedError
