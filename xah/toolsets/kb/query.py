from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import Field
from qdrant_client.http import models

from corio import strings
from corio.db.search.document import Document
from corio.db.search.embedder import EmbeddingBusyError
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output, OutputString
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.kb.db import WebPage
from xah.toolsets.kb.toolset import Knowledgebase
from xah.toolsets.kb.validators import CollectionValidator

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class DocumentHitsOutput(Output):
    """

    Documents matching a semantic query.

    """

    hits: Exposed[list[Document]]

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the hits, noting when the query found nothing.

        """
        if not self.hits:
            return [self.content_block("The query returned no results.")]
        return super().content


class Input(InputBase):
    """

    Semantic query text and the collection to search.

    """

    query: str = Field(
        description=strings.trim("""
        Text query to run against the document type.
        Note that this is a **semantic** search, not keyword.
        Stuffing the query with many semantically-similar keywords will not perform well.
        """)
    )
    collection_id: str = Field(description="Collection ID to search.")

    @property
    def title(self) -> str:
        """

        Projected title naming the collection and query preview.

        """
        query = self.preview(self.query, limit=20)
        return f"Searching knowledge `{self.collection_id}` for `{query}`"


class Query(Tool[Knowledgebase], Input):
    """

    Run a text query against a knowledgebase document type.

    """

    KIND = Kinds.SEARCH

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator enforcing collection access rules.

        """
        return [CollectionValidator]

    async def run(self) -> DocumentHitsOutput | OutputString:
        """

        Run the semantic query and point the agent at chunk paging.

        """
        collection = self.toolset.collection_for(self.collection_id)
        runtime_filter = None
        if collection is WebPage:
            runtime_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="collection_id",
                        match=models.MatchValue(value=self.collection_id),
                    )
                ]
            )

        try:
            results = await anext(collection.query(
                texts=[self.query],
                client=self.toolset.client,
                runtime_filter=runtime_filter,
            ))
        except EmbeddingBusyError:
            return OutputString(output='Semantic search unavailable: embeddings are busy. Use direct source reads instead.')

        if not results.hits:
            return DocumentHitsOutput(hits=[])

        from xah.toolsets.kb.get import Get
        msg=strings.trim(f"""
            These are excerpts matching your query only.
            Use the {self.toolset.get_name(Get)} tool to page through documents of interest.
        """)
        self.feedback(msg)

        return DocumentHitsOutput(hits=results.hits)
