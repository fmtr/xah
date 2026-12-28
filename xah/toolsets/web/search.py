from __future__ import annotations

from typing import TYPE_CHECKING

from corio import dm
from pydantic import Field

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.web.base import WebTool
from xah.toolsets.web.toolset import Web

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class WebSearchResult(dm.Base):
    """

    One ranked result returned by a web search.

    """

    title: Exposed[str | None] = None
    url: Exposed[str]
    content: Exposed[str | None] = None
    score: Exposed[float | None] = None
    raw_content: Exposed[str | None] = None


class WebSearchOutput(Output):
    """

    Search query, optional provider answer and its results.

    """

    query: Exposed[str | None] = None
    answer: Exposed[str | None] = None
    results: Exposed[list[WebSearchResult]]


class Input(InputBase):
    """

    Query to run against the configured web search provider.

    """

    query: str = Field(description="Web search query.")

    @property
    def title(self) -> str:
        """

        Projected title previewing the query.

        """
        return f"Searching the web for `{self.preview(self.query, limit=20)}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The full query text.

        """
        return [self.content_block(f"Query: {self.query}")]


class Search(WebTool[Web], Input):
    """

    Search the web and return relevant sources and an answer.

    """

    KIND = Kinds.SEARCH

    async def run(self) -> WebSearchOutput:
        """

        Run the provider search and project its results.

        """
        try:
            result = await self.client.search(
                query=self.query,
                search_depth="advanced",
                topic="general",
                max_results=5,
                include_answer="advanced",
                include_raw_content=False,
                include_images=False,
            )
            return WebSearchOutput.model_validate(result)
        except Exception as error:
            self.fail(error)
