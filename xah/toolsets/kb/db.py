from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Annotated, ClassVar

from pydantic import Field

from corio.db.search.builder import Builder
from corio.db.search.document import Document, Index, Point
from corio.hash import get_hash_int
from corio.function import ccp

from xah.toolsets.base.exposure import Exposed


class WebPage(Document):
    """

    A fetched web page stored as searchable Markdown.

    """

    # Inherited fields are redeclared to mark them exposed for the REPL.
    id: Exposed[Annotated[str, Index()]] = Field()
    text: Exposed[str]
    chunk_idx: Exposed[Annotated[int | None, Index()]] = Field(default=None)
    collection_id: Exposed[Annotated[str, Index()]]
    title: Exposed[Annotated[str, Index()]]
    url: Exposed[Annotated[str, Index()]]
    APPROVAL: ClassVar[bool] = False
    IS_MULTI = False

    @ccp
    def Point(cls) -> type[Point]:
        """

        Point class paired with this document class.

        """
        point = type(
            f"{cls.__name__}{Point.__name__}",
            (Point,),
            {"__module__": cls.__module__, "Document": cls},
        )
        return point

    @ccp
    def Builder(cls) -> type[Builder]:
        """

        Builder that stores this document type.

        """
        return WebPageBuilder


class WebPageBuilder(Builder):
    """

    Build a WebPage collection from runtime documents.

    """

    Document = WebPage

    @asynccontextmanager
    async def disable_hnsw(self) -> AsyncIterator[None]:
        """

        No HNSW index to disable for this collection.

        """
        yield

    def get_point(self, data: WebPage) -> Point:
        """

        Build the hash-keyed point holding the document.

        """
        point = self.Document.Point(
            id=get_hash_int(data.id),
            vector=[],
        )
        point.document = data
        return point
