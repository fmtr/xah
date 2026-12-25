import asyncio

import humanize
from pydantic import Field
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.utils.toolset import Utils


class Input(InputBase):
    seconds: float = Field(default=10, ge=0, description="Number of seconds to wait.")

    @property
    def title(self) -> str:
        duration = humanize.precisedelta(self.seconds, format="%0.1f")
        return f"Sleeping for {duration}"



class Sleep(Tool[Utils], Input):
    """

    Pause for up to the specified duration. Return early when harness feedback arrives.

    """

    KIND = Kinds.OTHER

    async def run(self) -> str:
        try:
            async with asyncio.timeout(self.seconds):
                await self.ctx.deps.feedback.ready.wait()
        except TimeoutError:
            duration = humanize.precisedelta(self.seconds, format="%0.1f")
            return f"Slept for {duration}."
        return 'Woke for harness feedback.'
