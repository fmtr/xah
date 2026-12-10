from functools import cached_property

from pydantic_ai import RunContext
from pydantic_ai.messages import InstructionPart
from tavily import AsyncTavilyClient

from corio import strings
from corio.iterator import ilist
from xah.options import base as options
from xah.class_collections import classes
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.terminal.kill import Kill
from xah.toolsets.terminal.send import Send
from xah.toolsets.terminal.status import Status
from xah.toolsets.terminal.toolset import Terminals
from xah.toolsets.web.fetch import Fetch
from xah.toolsets.web.research import Research
from xah.toolsets.web.request import Request
from xah.toolsets.web.search import Search
from xah.toolsets.web.option import ResearchModel
from xah.toolsets.web.websocket import WebSocket
from xah.toolsets.web.websocket_send import WebSocketSend


class Web(Toolset):
    """Search and research the web."""

    @cached_property
    def client(self) -> AsyncTavilyClient:
        return AsyncTavilyClient()

    @classes
    def Tools(cls):
        return [Fetch, Research, Request, WebSocket, WebSocketSend]

    async def get_instructions(self, ctx: RunContext) -> list[InstructionPart]:
        open_name = self.get_name(WebSocket)
        send_name = self.get_name(WebSocketSend)
        status_name = Terminals.get_name(Status)
        kill_name = Terminals.get_name(Kill)
        raw_send_name = Terminals.get_name(Send)
        text = strings.trim(f"""
            Open a WebSocket session with `{open_name}` and write messages with `{send_name}`.
            Inspect the transcript with `{status_name}` or read the terminal log.
            Stop the client with `{kill_name}`. If you also use `{raw_send_name}`,
            leave stdin at a line boundary before switching back to `{send_name}`.
        """)
        return [InstructionPart(content=text)]

    @cached_property
    def options(self) -> ilist[options.Select]:
        parent_options = super().options
        options = ilist(parent_options)
        research_model = ResearchModel.from_value(name=self.name)
        options.append(research_model)
        return options
