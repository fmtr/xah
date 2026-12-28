from __future__ import annotations

from typing import TYPE_CHECKING

from corio import strings
from xah.toolsets.base.exposure import Exposed
from xah.toolsets.base.output import Output
from xah.toolsets.base.input import Input as InputBase
from xah.toolsets.base.tool import Kinds, Tool
from xah.toolsets.kb.history import ResearchHistory
from xah.toolsets.kb.toolset import Knowledgebase

if TYPE_CHECKING:
    from xah.toolsets.base.projection.base import ProjectionContent


class KnowledgeCollectionsOutput(Output):
    """

    Projection listing every searchable knowledge collection.

    """

    collections: Exposed[list[ResearchHistory]]

    @property
    def content(self) -> list[ProjectionContent]:
        """

        Project one block per collection.

        """
        return [
            self.content_block(
                strings.trim(f"## `{collection.id}`", collection.desc)
            )
            for collection in self.collections
        ]


class Input(InputBase):
    """

    Marker input for listing knowledge collections.

    """

    @property
    def title(self) -> str:
        """

        Projected title for the collection listing.

        """
        return "Listing knowledge collections"


class List(Tool[Knowledgebase], Input):
    """

    List known research collections and fixed document collections.

    """

    KIND = Kinds.READ

    async def run(self) -> KnowledgeCollectionsOutput:
        """

        Combine research and fixed collections into one listing.

        """
        research = self.toolset.history
        fixed = [collection.history for collection in self.toolset.Collections]
        return KnowledgeCollectionsOutput(collections=research + fixed)
