from pydantic_core import to_json

from xah.toolsets.subagent.base import Managed


class Configure(Managed):
    """

    Select a model advertised in the agent's configuration between turns.

    """

    model: str

    async def run(self):
        await self.controller.configure({'model': self.model})
        return to_json(self.controller.config).decode()
