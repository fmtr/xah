from corio import dt
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.utils.toolset import Utils


class Input(InputBase):
    @property
    def title(self) -> str:
        return "Checking local time"


class Time(Tool[Utils], Input):
    """

    Read the current local date, time and time zone.

    """

    KIND = Kinds.READ

    async def run(self) -> str:
        now = dt.now().astimezone()
        current_datetime = now.strftime("%A, %B %d, %Y %H:%M %Z")
        return f"Current local time: {current_datetime}."
