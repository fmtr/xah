from __future__ import annotations

from functools import cached_property
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tavily import AsyncTavilyClient

from corio.iterator import ilist
from xah.options import base as options
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.web.option import ResearchModel


class Web(Toolset):
    """

    Search and research the web.

    """

    @cached_property
    def client(self) -> AsyncTavilyClient:
        """

        Shared search client used by the web tools.

        """
        from tavily import AsyncTavilyClient

        return AsyncTavilyClient()

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Web tools exposed by this toolset.

        """
        from xah.toolsets.web.fetch import Fetch
        from xah.toolsets.web.research import Research
        from xah.toolsets.web.request import Request
        from xah.toolsets.web.websocket import WebSocket
        from xah.toolsets.web.websocket_send import WebSocketSend

        return [Fetch, Research, Request, WebSocket, WebSocketSend]

    @cached_property
    def options(self) -> ilist[options.Select]:
        """

        Default options plus the research model selection.

        """
        parent_options = super().options
        options = ilist(parent_options)
        research_model = ResearchModel.from_value(name=self.name)
        options.append(research_model)
        return options
