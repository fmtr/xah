from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import Field
from qdrant_client.http import models

from corio import strings
from corio.db.search.document import Document
from xah.class_collections import classes
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.kb.db import WebPage
from xah.toolsets.kb.toolset import Knowledgebase
from xah.toolsets.kb.validators import CollectionValidator

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class DocumentChunksOutput(Output):
    """

    Requested chunks of one stored document.

    """

    chunks: Exposed[list[Document]]

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project the chunks, noting when none were found.

        """
        if not self.chunks:
            return [self.content_block("No chunks were found for the requested document.")]
        return super().content


class Input(InputBase):
    """

    Collection and document to read, with the chunk indexes to fetch.

    """

    collection_id: str = Field(description="Collection ID for the document to fetch chunks from.")
    document_id: str = Field(description="Document ID to fetch chunks from.")
    chunks: list[int] = Field(
        min_length=1,
        max_length=5,
        description="Chunk indexes to fetch; select at most five chunks.",
    )

    @property
    def title(self) -> str:
        """

        Projected title naming the document and chunk count.

        """
        chunk_count = strings.suffix_plural(len(self.chunks), "chunk")
        return f"Getting {chunk_count} from knowledge `{self.collection_id}` for `{self.document_id}`"


class Get(Tool[Knowledgebase], Input):
    """

    Used to page through documents of interest found by search.

    """

    KIND = Kinds.READ

    @classes
    def Validators(cls) -> list[type[Tool]]:
        """

        Validator enforcing collection access rules.

        """
        return [CollectionValidator]

    async def run(self) -> DocumentChunksOutput:
        """

        Fetch the requested chunks from the collection.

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

        chunks = await collection.get_chunks(
            client=self.toolset.client,
            id=self.document_id,
            chunks=self.chunks,
            runtime_filter=runtime_filter,
        )
        return DocumentChunksOutput(chunks=chunks)
