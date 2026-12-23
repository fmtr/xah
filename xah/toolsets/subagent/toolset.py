import asyncio

from corio.function import cp
from corio.iterator import ilist

from xah.class_collections import classes
from xah.harness.controller import Controller
from xah.toolsets.base.toolset import Toolset


class Subagent(Toolset):
    """

    Delegate work to persistent agents. Wait for completion feedback rather than polling.

    """

    @cp
    def agents(self) -> ilist[Controller]:
        return ilist()

    async def close_session(self):
        await asyncio.gather(*(agent.close() for agent in self.agents))
        self.agents.clear()

    @classes
    def Tools(cls):
        from xah.toolsets.subagent.cancel import Cancel
        from xah.toolsets.subagent.close import Close
        from xah.toolsets.subagent.configure import Configure
        from xah.toolsets.subagent.inspect import Inspect
        from xah.toolsets.subagent.result import Result
        from xah.toolsets.subagent.send import Send
        from xah.toolsets.subagent.start import Start
        from xah.toolsets.subagent.status import Status

        return [Start, Send, Status, Inspect, Result, Configure, Cancel, Close]
