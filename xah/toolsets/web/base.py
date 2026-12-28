import asyncio
import re
from collections.abc import AsyncIterator
from functools import cached_property
from typing import ClassVar, Never

from corio import Constants
from corio.logs import logger
from crawl4ai import (
    AsyncWebCrawler,
    BrowserConfig,
    CacheMode,
    CrawlerRunConfig,
    DefaultMarkdownGenerator,
    PruningContentFilterLXML,
)
from crawl4ai.antibot_detector import is_blocked
from corio import dm
from pydantic_ai import ToolFailed
from tavily import AsyncTavilyClient

from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.tool import Tool


class FetchResult(dm.Base):
    """

    The readable result or failure explanation for one URL.

    """

    url: Exposed[str]
    title: Exposed[str | None] = None
    text: Exposed[str | None] = None
    error: Exposed[str | None] = None

    @property
    def succeeded(self) -> Exposed[bool]:
        """

        Whether the fetch produced readable text.

        """
        return self.error is None


class WebTool(Tool):
    """

    Base for tools sharing the web search client and browser configuration.

    """

    FETCH_TIMEOUT: ClassVar[int] = 60

    @cached_property
    def client(self) -> AsyncTavilyClient:
        """

        Shared search client from the web toolset.

        """
        return self.toolset.client

    @cached_property
    def browser(self) -> BrowserConfig:
        """

        Headless browser configuration used for fetching.

        """
        return BrowserConfig(headless=True)

    @cached_property
    def generator(self) -> DefaultMarkdownGenerator:
        """

        Markdown generator pruning low-relevance page content.

        """
        return DefaultMarkdownGenerator(
            content_filter=PruningContentFilterLXML(threshold=0.6)
        )

    @cached_property
    def config(self) -> CrawlerRunConfig:
        """

        Crawler run configuration applying the timeout and markdown generator.

        """
        return CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            markdown_generator=self.generator,
            page_timeout=self.FETCH_TIMEOUT * 1000,
            wait_for_timeout=self.FETCH_TIMEOUT * 1000,
            max_retries=0,
        )

    async def fetch_url(self, crawler: AsyncWebCrawler, url: str) -> FetchResult:
        """

        Fetch one page, converting failures and blocks into result errors.

        """
        try:
            async with asyncio.timeout(self.FETCH_TIMEOUT):
                result = await crawler.arun(url, config=self.config)
        except TimeoutError:
            return FetchResult(url=url, error="The request timed out.")
        except Exception as error:
            return FetchResult(url=url, error=self.error_detail(error))

        if not result.success:
            error = result.error_message or "The page could not be fetched."
            return FetchResult(url=url, error=error)

        blocked, reason = is_blocked(
            result.status_code,
            result.html,
            result.error_message,
        )
        if blocked:
            return FetchResult(url=url, error=reason or "The page was blocked by anti-bot protection.")

        markdown = result.markdown.fit_markdown or result.markdown.raw_markdown
        text = re.sub(r"\n{3,}", "\n\n", markdown).strip()
        if not text:
            return FetchResult(url=url, error="The page contained no readable text.")

        title = result.metadata.get("title") or url or Constants.PROMPT_NONE_SPECIFIED
        return FetchResult(url=url, title=title, text=text)

    async def fetch(self, urls: list[str]) -> AsyncIterator[FetchResult]:
        """

        Fetch every URL concurrently in one browser session.

        """
        async with AsyncWebCrawler(config=self.browser) as crawler:
            results = await asyncio.gather(
                *(self.fetch_url(crawler, url) for url in urls)
            )

        for result in results:
            yield result

    def error_detail(self, error: Exception) -> str:
        """

        Readable exception name and message for a failure.

        """
        name = type(error).__name__
        detail = str(error).strip()
        if detail:
            return f"{name}: {detail}"
        if error.__cause__:
            return f"{name}: {error.__cause__!r}"
        return name

    def fail(self, error: Exception) -> Never:
        """

        Log the failure and abort the tool call with its detail.

        """
        tool_name = self.toolset.get_name(type(self))
        detail = self.error_detail(error)
        message = f"{tool_name} failed: {detail}"
        logger.warning(message)
        raise ToolFailed(message) from error
