from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from corio.iterator import enlist
from pydantic_ai import Agent, RunContext

from xah.instructions.base import Instruction

if TYPE_CHECKING:
    from xah.harness.base import Harness
    from xah.harness.deps import HarnessAgentDeps


class Instructions:
    """

    Run and register the instruction sources a harness declares.

    """

    @staticmethod
    async def from_ctx(
        ctx: RunContext[HarnessAgentDeps],
        harness_type: type[Harness],
        instruction_type: type[Instruction],
    ) -> str:
        """

        Run one instruction and join its passages into one prompt block.

        """
        instruction = instruction_type(ctx=ctx, harness_type=harness_type)
        passages = enlist(await instruction.run())
        return "\n\n".join(passages)

    @classmethod
    def callback(
        cls,
        harness_type: type[Harness],
        instruction_type: type[Instruction],
    ) -> Callable[[RunContext[HarnessAgentDeps]], Awaitable[str]]:
        """

        Wrap an instruction type as an agent instructions callback.

        """
        async def from_context(ctx: RunContext[HarnessAgentDeps]) -> str:
            return await cls.from_ctx(ctx, harness_type, instruction_type)

        return from_context

    @classmethod
    def register(cls, agent: Agent, harness_type: type[Harness]) -> None:
        """

        Attach every instruction the harness declares to the agent.

        """
        for instruction_type in harness_type.Instructions:
            agent.instructions(
                cls.callback(harness_type, instruction_type),
                name=instruction_type.__name__,
            )
