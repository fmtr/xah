from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import Field

from corio import dt
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.output import Output
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.utils.toolset import Utils

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class TimeOutput(Output):
    now: Exposed[datetime] = Field(
        description="Current local date and time, including the time zone.",
    )

    @property
    def summary(self) -> str:
        formatted = self.now.strftime("%A, %B %d, %Y %H:%M %Z")
        return f"Current local time: {formatted}."

    @property
    def content(self) -> list[ProjectionContent]:
        return [self.content_block(self.summary)]


class Input(InputBase):
    @property
    def title(self) -> str:
        return "Checking local time"


class Time(Tool[Utils], Input):
    """

    Read the current local date, time and time zone.

    """

    KIND = Kinds.READ

    async def run(self) -> TimeOutput:
        return TimeOutput(now=dt.now().astimezone())
