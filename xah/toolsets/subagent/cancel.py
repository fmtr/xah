from pydantic_core import to_json

from xah.toolsets.subagent.base import Managed


class Cancel(Managed):
    """

    Interrupt the active turn without closing the session.

    """

    async def run(self):
        await self.controller.cancel()
        return to_json(self.summary(self.controller)).decode()
