from pydantic import Field

from xah.server.acp.client import Options
from xah.toolsets.audition.tool import AuditionTool


class Configure(AuditionTool):
    """

    Inspect or set advertised ACP options between turns. Applied in order, not atomically.

    """

    options: Options = Field(default_factory=dict)

    async def run(self):
        if self.options:
            await self.controller.configure(self.options)
        return self.controller.configuration
