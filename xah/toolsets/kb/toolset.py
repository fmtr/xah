from functools import cached_property

from corio.db.search.client import Client
from corio.db.search.document import Document
from corio.function import cp
from corio.iterator import ilist
from xah.class_collections import classes
from xah.toolsets.base.tool import Tool
from xah.toolsets.base.toolset import Toolset
from xah.toolsets.kb.db import WebPage
from xah.toolsets.kb.history import ResearchHistory


class Knowledgebase(Toolset):
    """

    Search and retrieve web pages and fixed collections.

    """

    @classes
    def Tools(cls) -> list[type[Tool]]:
        """

        Knowledgebase tools exposed by this toolset.

        """
        from xah.toolsets.kb.get import Get
        from xah.toolsets.kb.list import List
        from xah.toolsets.kb.query import Query

        return [Query, Get, List]

    @classes
    def Collections(cls) -> list[type[Document]]:
        """

        Fixed document collections registered by the harness.

        """
        return []

    @cp
    def history(self) -> ilist[ResearchHistory]:
        """

        Research history recorded during the session.

        """
        return ilist()

    @cached_property
    def client(self) -> Client:
        """

        In-memory search database client.

        """
        return Client(location=Client.MEMORY)

    def collection_for(self, collection_id: str) -> type[Document]:
        """

        Resolve a collection class, defaulting to web pages.

        """
        if collection_id in self.Collections.name:
            return self.Collections.name[collection_id]
        return WebPage
