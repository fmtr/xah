from functools import cached_property

from cached_classproperty import cached_classproperty
from corio.iterator import ilist
from xah.options import base as options
from xah.class_collections import classes
from tavily import AsyncTavilyClient

from xah.toolsets.base.toolset import Toolset
from xah.toolsets.web.fetch import Fetch
from xah.toolsets.web.research import Research
from xah.toolsets.web.request import Request
from xah.toolsets.web.search import Search
from xah.toolsets.web.option import ResearchModel


class Web(Toolset):
    """Search and research the web."""

    @cached_property
    def client(self) -> AsyncTavilyClient:
        return AsyncTavilyClient()

    @classes
    def Tools(cls):
        return [Fetch, Research, Request]

    @cached_property
    def options(self) -> ilist[options.Select]:
        parent_options = super().options
        options = ilist(parent_options)
        research_model = ResearchModel.from_value(name=self.name)
        options.append(research_model)
        return options
