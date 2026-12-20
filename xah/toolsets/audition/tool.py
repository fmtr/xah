from typing import Annotated

from acp.exceptions import RequestError
from pydantic import Field
from pydantic_ai import ModelRetry

from xah.toolsets.audition.controller import Controller, json_value
from xah.toolsets.base.tool import Tool


Wait = Annotated[float, Field(ge=0, le=120, description='Maximum seconds; zero returns immediately.')]


class AuditionTool(Tool):
    id: str

    async def on_run(self):
        try:
            result = await self.run()
        except (RequestError, ValueError) as error:
            raise ModelRetry(str(error)) from error
        return json_value.dump_json(result).decode()

    @property
    def controller(self) -> Controller:
        if self.id not in self.toolset.runs:
            raise ModelRetry('Unknown id; inspect without an id to list sessions')
        return self.toolset.runs[self.id]
