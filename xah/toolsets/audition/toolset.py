import asyncio
from functools import cached_property

from xah.class_collections import classes
from xah.toolsets.audition.controller import Controller
from xah.toolsets.base.toolset import Toolset


class Audition(Toolset):
    """

    Launch and interact with independent ACP agents in copied workspaces.

    """

    @cached_property
    def runs(self) -> dict[str, Controller]:
        return {}

    async def close_session(self):
        await asyncio.gather(*(run.close() for run in self.runs.values()))

    @classes
    def Tools(cls):
        from xah.toolsets.audition.cancel import Cancel
        from xah.toolsets.audition.close import Close
        from xah.toolsets.audition.configure import Configure
        from xah.toolsets.audition.inspect import Inspect
        from xah.toolsets.audition.launch import Launch
        from xah.toolsets.audition.prompt import Prompt
        from xah.toolsets.audition.respond import Respond

        return [Launch, Configure, Prompt, Inspect, Respond, Cancel, Close]
