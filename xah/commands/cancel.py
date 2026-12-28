from typing import Literal

from pydantic_acp import SlashCommandResult
from pydantic_settings import CliPositionalArg

from xah.commands.base import Command


class CancelAll(Command):
    """

    Interrupt all descendant turns without closing their sessions: /cancel all.

    """

    NAME = 'cancel'
    target: CliPositionalArg[Literal['all']]

    async def run(self) -> SlashCommandResult:
        """

        Cancel active subagent turns and report the result.

        """
        from xah.toolsets.subagent.toolset import Subagent

        await self.deps.toolsets.all.cls[Subagent].cancel_turns()
        return SlashCommandResult(text='Cancelled active subagent turns.')
