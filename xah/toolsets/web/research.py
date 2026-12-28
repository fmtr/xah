from __future__ import annotations

from collections.abc import AsyncIterator
from enum import auto
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar
from uuid import uuid4

from corio import Constants, strings
from corio.enums import MapEnum
from corio.db.search.client import Client
from corio.db.search.embedder import EmbeddingBusyError
from pydantic import Field, field_validator
from xah.toolsets.base.toolset import Toolset

from corio.function import cp
from corio.hash import get_hash_readable
from xah.class_collections import classes
from xah.harness.base import Harness
from xah.instructions.base import Instruction
from xah.toolsets.base.common import ToolsetBase
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.kb.db import WebPage
from xah.toolsets.kb.history import ResearchHistory

from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.subagent.base import SubagentTool, Wait
from xah.toolsets.web.base import WebTool
from xah.toolsets.web.search import Search
from xah.toolsets.web.option import ResearchModel
from xah.toolsets.web.toolset import Web

if TYPE_CHECKING:
    from xah.toolsets.kb.toolset import Knowledgebase
    from xah.toolsets.base.projection.base import ProjectionContent
    from xah.toolsets.subagent.base import Summary


class ResearchOutput(Output):
    """

    Ranked source URLs, an optional answer and a short topic description.

    """

    MSG_HTTPS: ClassVar[str] = "Each URL must start with https://"

    urls: Exposed[list[str]] = Field(description=f"Relevance-ranked URLs. {MSG_HTTPS}")
    answer: Exposed[str | None] = Field(
        default=None,
        description="A potential definitive answer to the research query based on the search results, if one exists.",
    )
    desc: Exposed[str] = Field(description="Describe the research topic in one short sentence. Omit indexing and collection status.")

    @property
    def title(self) -> str:
        """

        Title showing the subagent status and source count.

        """
        source_count = strings.suffix_plural(len(self.urls), "source")
        return f"{self.request.input.title} {Constants.ARROW_RIGHT} {self.inline_code(str(self.status))} {Constants.ARROW_RIGHT} {source_count}"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Topic description, optional answer and linked sources.

        """
        content = [self.content_block(self.desc)]
        if self.answer:
            content.append(self.content_block(self.answer))
        content.extend(
            self.resource_link_content(url, name=url, title=url)
            for url in self.urls
        )
        return content

    @field_validator("urls")
    @classmethod
    def urls_use_https(cls, urls: list[str]) -> list[str]:
        """

        Reject any source URL that is not served over HTTPS.

        """
        for url in urls:
            if not url.startswith("https://"):
                raise ValueError(cls.MSG_HTTPS)
        return urls


class IndexedResearch(ResearchOutput):
    """

    Research result whose sources were stored in a knowledge collection.

    """

    collection_id: Exposed[str]


class Depth(MapEnum):
    """

    How much search effort the Research tool should spend.

    """

    QUICK = auto(), "A quick, cursory review using 1 or 2 sets of terms."
    STANDARD = auto(), "A focused review using several sets of terms and a small set of sources."
    THOROUGH = auto(), "A detailed review using multiple refined searches and source pages."
    INTENSIVE = auto(), "A comprehensive review using extensive searches, thorough search term harvesting and refinement and source coverage."


class HarnessResearch(Harness):
    """

    Select relevant web pages for a research request.

    """

    instructions = strings.trim(f"""        
        ## Process
        
        Research the user's request sequentially and systematically. Do not generate or
        submit batches of speculative queries, and do not spam random/similar search terms.

        - Translate the request into an initial, focused search query that captures the
          subject, timeframe, geography, perspective, or other constraints that matter.
        - Run exactly **one search query at a time**.
        - Assess the quality of the returned results before searching again: check whether
          they are relevant to the request, specific enough to answer it, and likely to
          lead to useful, readable source pages.
        - Harvest useful terminology from the results, including names, alternate
          spellings, technical terms, dates, places, organisations, and distinctive
          phrases.
        - Use those discoveries to refine the next query. Change the wording or angle
          deliberately rather than repeating an equivalent query.
        - Repeat this assess, harvest, and refine cycle one query at a time until the
          search terms are strong and the results provide good coverage of the request.
        - Prefer queries that investigate different meaningful aspects of the request,
          rather than queries that differ only cosmetically.
        - Keep track of promising pages across searches and remove duplicate URLs.
        
        ## Requested Depth

        Follow the requested research depth. Do not perform work beyond the requested depth.
        Use the depth to determine how many search terms and sources to investigate, while still prioritising relevant, high-quality results.

        ## Choose Suitable Pages

        - Select pages that are likely to contain the requested information directly and
          can be read by an agent without further navigation.
        - Prefer substantive primary sources, official publications, reputable reference
          works, and well-supported specialist sources when they are available.
        - Prefer pages with clear, accessible text over pages whose useful content is
          mainly embedded in images, video, interactive widgets, or downloadable files.
        - Choose a small, relevant set of complementary pages rather than every plausible
          result; coverage and source quality matter more than quantity.
        - Include sources that directly address the request, not merely pages that mention
          its keywords.
        - Search output contains excerpts only, not full pages. A URL will contain more content than its excerpt, so choose sources accordingly.
        
        ### Avoid

        - Landing pages that do not contain the relevant material.
        - Search-result pages, link farms, link lists, and directories whose useful
          content requires further navigation.
        - Paywalls, login-gated pages, and sources that cannot be fetched or read.
        - Duplicates, near-duplicates, syndicated copies, and pages with little
          substantive content.
        - Search queries assembled from unsupported guesses or an unstructured list of
          synonyms.
          
        ## Output
        
        Describe the research topic in `desc`. The harness handles indexing after you
        return, so do not report whether it is available or a collection was created.
        Return a relevance-ranked shortlist of URLs and, when supported by high-quality
        search material, a potential answer. Do not return search queries, explanations,
        titles, citations, or search-result objects.

        ## Answer
        
        - The results of each search provides an extra field with a ready-made answer to its query.
        - When providing your own answer, synthesize it from the highest-quality information available in:
            - The answer fields from each search.
            - The contents of the search excerpts.        
        - If the aggregated sources do not contain a good-quality answer, you may choose not to provide one.
        - Tailor your answer to the request and its depth: this can be very short for simple requests, much longer for more invovled ones.
        - Similarly, some open-ended requests - e.g. "Tell me about the East Germany" - are not amenable to a single, definitive answer. You should also omit one in such cases.        
    """)

    @cached_property
    def output(self) -> type[ResearchOutput]:
        """

        Output model the research subagent must return.

        """
        return ResearchOutput

    @classes
    def Instructions(cls) -> list[type[Instruction]]:
        """

        Static instructions carrying the research process prompt.

        """
        from xah.instructions.static import Static

        return [Static]

    @classes
    def Toolsets(cls) -> list[type[ToolsetBase]]:
        """

        Toolsets the research subagent may use.

        """
        from xah.toolsets.context.toolset import Context
        from xah.toolsets.web.toolset import Web as WebBase

        class Web(WebBase):
            """

            Toolset exposing only Search to the research subagent.

            """

            @classes
            def Tools(cls) -> list[type[Tool]]:
                """

                Only the search tool is exposed to the subagent.

                """
                return [Search]

        return [Web, Context]


class Input(InputBase):
    """

    Research request, how deep to go and how long to wait for the subagent.

    """

    wait: Wait = 5
    depth: Depth = Field(description=Depth.descriptions)
    prompt: str = Field(description="Research request, including detailed instructions for what to investigate.")

    @property
    def title(self) -> str:
        """

        Projected title naming the depth and previewing the request.

        """
        return f"Research **{self.depth.name}** `{self.preview(self.prompt, limit=20)}`"

    @property
    def content(self) -> list[ProjectionContent]:
        """

        The depth line followed by the request.

        """
        text = strings.trim(f"Depth: {self.depth}", self.prompt)
        return [self.content_block(text)]


class Research(SubagentTool[Web], WebTool[Web], Input):
    """

    Start a new web investigation and return its agent ID.

    """

    KIND = Kinds.SEARCH

    FETCH_TIMEOUT: ClassVar[int] = 60

    @cached_property
    def collection_id(self) -> str:
        """

        Identifier reserved for this investigation's collection.

        """
        return get_hash_readable(str(uuid4()), length=4)

    @cached_property
    def knowledgebase(self) -> Knowledgebase:
        """

        Knowledgebase toolset used to store fetched pages.

        """
        from xah.toolsets.kb.toolset import Knowledgebase

        return self.ctx.deps.toolsets.all.name[Knowledgebase.name]

    @cached_property
    def client(self) -> Client:
        """

        Search database client for the knowledgebase.

        """
        return self.knowledgebase.client

    Harness = HarnessResearch

    @classmethod
    def usage(cls, toolset: type[Toolset]) -> str:
        """

        Code-mode guidance on starting and following up with a researcher.

        """
        from xah.toolsets.kb.query import Query
        from xah.toolsets.kb.toolset import Knowledgebase
        from xah.toolsets.subagent.send import Send
        from xah.toolsets.subagent.toolset import Subagent

        text = strings.trim(f"""
            # {toolset.name}

            - Use `tool.{toolset.get_name(cls)}` to start a new investigation.
            - Wait for research to finish. Don't try to bypass it with other web tools.
            - Keep the researcher open and use `tool.{Subagent.get_name(Send)}` with its agent ID for follow-ups.
            - Trust the result's `collection_id` field, not the researcher's description, for collection status. Only use `tool.{Knowledgebase.get_name(Query)}` to search indexed sources if the result includes `collection_id`.
        """)
        return text

    @property
    def model_id(self) -> str:
        """

        Model the researcher runs on, honouring the option override.

        """
        selected = self.toolset.options.cls[ResearchModel].value
        if selected == ResearchModel.DEFAULT:
            return self.ctx.deps.models.current.model_id
        return selected

    @cp
    def agent_request(self) -> str:
        """

        Subagent prompt stating the depth before the request.

        """
        return strings.trim(f'# Requested Depth {self.depth}', self.depth.description, self.prompt)

    async def run(self) -> Summary:
        """

        Start the researcher, pin its model and submit the request.

        """
        agent = await self.start()
        await agent.configure({'model': self.model_id})
        agent.process_result = self.process_result
        return await self.submit(agent, self.agent_request, self.wait)

    async def process_result(self, output: ResearchOutput) -> ResearchOutput:
        """

        Fetch and index deeper results, returning collection status.

        """
        if self.depth in {Depth.QUICK, Depth.STANDARD}:
            return output

        documents = [page async for page in self.fetch(output.urls)]
        if not documents:
            return output

        try:
            await WebPage.build(data=documents, client=self.client)
        except EmbeddingBusyError:
            self.feedback('Embedding is busy. Use the returned sources directly; indexing did not complete.')
            return output

        history = self.knowledgebase.history
        if entry := history.id.get(self.collection_id):
            entry.desc = output.desc
        else:
            history.append(ResearchHistory(id=self.collection_id, desc=output.desc))

        return IndexedResearch(collection_id=self.collection_id, urls=output.urls, answer=output.answer, desc=output.desc)

    async def fetch(self, urls: list[str]) -> AsyncIterator[WebPage]:
        """

        Fetch pages and keep the readable ones as collection documents.

        """
        async for result in super().fetch(urls):
            if not result.succeeded:
                continue
            yield WebPage(
                id=get_hash_readable(result.url + result.text, length=8),
                collection_id=self.collection_id,
                title=result.title,
                url=result.url,
                text=result.text,
            )
