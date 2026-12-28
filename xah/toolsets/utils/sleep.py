import asyncio
from typing import TYPE_CHECKING

import humanize
from pydantic import Field

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.utils.toolset import Utils

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class SleepOutput(Output):
    """

    Requested wait and whether harness feedback ended it early.

    """

    seconds: Exposed[float] = Field(description="Requested maximum duration in seconds.")
    woke: Exposed[bool] = Field(description="Whether the wait ended early for harness feedback.")

    @property
    def summary(self) -> str:
        """

        Human-readable result of the pause.

        """
        if self.woke:
            return "Woke for harness feedback."

        duration = humanize.precisedelta(self.seconds, format="%0.1f")
        return f"Slept for {duration}."

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Summary as a text block.

        """
        return [self.content_block(self.summary)]


class Input(InputBase):
    """

    Maximum number of seconds to pause.

    """

    seconds: float = Field(default=10, ge=0, description="Number of seconds to wait.")

    @property
    def title(self) -> str:
        """

        Projected title naming the requested duration.

        """
        duration = humanize.precisedelta(self.seconds, format="%0.1f")
        return f"Sleeping for {duration}"


class Sleep(Tool[Utils], Input):
    """

    Pause for up to the specified duration. Return early when harness feedback arrives.

    """

    KIND = Kinds.OTHER

    async def run(self) -> SleepOutput:
        """

        Wait for harness feedback until the requested timeout.

        """
        woke = True
        try:
            async with asyncio.timeout(self.seconds):
                await self.ctx.deps.feedback.ready.wait()
        except TimeoutError:
            woke = False

        return SleepOutput(seconds=self.seconds, woke=woke)
