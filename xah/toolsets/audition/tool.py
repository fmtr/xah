from typing import Annotated

from acp.exceptions import RequestError
from pydantic import Field
from pydantic_ai import ModelRetry

from xah.toolsets.audition.controller import Controller
from xah.toolsets.base.input import Input
from xah.toolsets.base.tool import Tool


Wait = Annotated[float, Field(ge=0, le=120, description='Maximum seconds; zero returns immediately.')]


class SessionInput(Input):
    id: str

    @property
    def content(self):
        return [self.content_block(self.detail)]


class AuditionTool(Tool):
    async def on_run(self):
        try:
            return await self.run()
        except (RequestError, ValueError) as error:
            raise ModelRetry(str(error)) from error

    @property
    def controller(self) -> Controller:
        if self.id not in self.toolset.runs:
            raise ModelRetry('Unknown id; inspect without an id to list sessions')
        return self.toolset.runs[self.id]
