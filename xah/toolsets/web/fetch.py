from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from corio import strings

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds
from xah.toolsets.web.base import FetchResult, WebTool
from xah.toolsets.web.toolset import Web

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class FetchOutput(Output):
    """

    Readable text fetched for each requested URL.

    """

    results: Exposed[list[FetchResult]]

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Each page as a titled section, or its failure line.

        """
        content: list[ProjectionContent] = []
        for result in self.results:
            title = result.title or result.url
            if result.succeeded:
                page = strings.trim(f"## {title}", result.text)
                content.append(self.content_block(page))
                content.append(
                    self.resource_link_content(
                        result.url,
                        name=title,
                        title=title,
                    )
                )
                continue

            content.append(self.content_block(f"Could not fetch {result.url}: {result.error}"))

        return content


class Input(InputBase):
    """

    Web page URLs to fetch in one call.

    """

    urls: Annotated[list[str], Field(min_length=1, description="One or more web page URLs to fetch.")]

    @property
    def title(self) -> str:
        """

        Title naming the single URL or counting the batch.

        """
        if len(self.urls) == 1:
            return f"Fetching `{self.urls[0]}`"
        return f"Fetching {len(self.urls)} URLs"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        One URL per line.

        """
        return [self.content_block(strings.join(self.urls, sep="\n"))]


class Fetch(WebTool[Web], Input):
    """

    Fetch web pages and return their readable text.

    """

    KIND = Kinds.FETCH

    async def run(self) -> FetchOutput:
        """

        Fetch every URL and project the results.

        """
        results = [result async for result in self.fetch(self.urls)]
        return FetchOutput(results=results)
